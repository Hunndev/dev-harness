"""hb needs 명령에 부를 때 정해지는 값 주기: 단계 커밋의 --commit-message와 계획의 --branch
(repair-preflight 할 일 04, 완료 기준 C14, C15, C16).

상황마다 임시 git 저장소에 할 일 하나짜리 작업 폴더를 만들고, 실제 hb.py를 subprocess로 부른다.
needs는 검사를 돌리지 않으므로 pytest가 깔리지 않은 파이썬에서도 돈다.

이 테스트가 기대는 글자(설명서 "라. needs에 부를 때 정해지는 값 주기"와 할 일 본문 "모양", "지킬 것"):
  --commit-message <글>   계획·평가·검수 단계의 커밋 항목이 ["git", "commit", "-m", <글>]이다 (경로 지정 없음).
                          주지 않거나 빈 글이면 지금처럼 자리 글자(<커밋 메시지>)가 남고 unrendered다
  --branch <이름>         계획 단계의 브랜치 항목이 ["git", "switch", "-c", <이름>]이다. 주지 않으면 자리 글자(<작업 브랜치>).
                          계획이 아닌 단계에 줌, 빈 이름, -로 시작하는 이름은 각각 다른 이유로 stop
                          (-로 시작하는 값은 --branch=<이름> 꼴로 줘야 argparse를 지난다)
  규칙의 글자             할 일별 커밋과 같다. 안전한 글자만이면 그대로, 빈칸이 들면 작은따옴표,
                          닫는 괄호·따옴표·셸 글자·글롭 글자가 들면 unrendered와 이유
  대조                    값을 다 준 단계는 unrendered가 비고 allowed 그대로가 ok. 하나 빼면 missing, 더하면 extra로 stop
  넓은 규칙               *로 끝나는 Bash(...) 규칙은 어디에도 없다
  할 일별 목록            지금 그대로 (메시지를 받지 못하면 missing: commit-message)
하네스 명령의 앞머리(파이썬, hb.py, 저장소의 경로)는 돌리는 환경의 것이라, 기대 글자에 그 값을 끼워 넣는다.
실행: <python> -m pytest tests/test_hb_needs_values.py
"""
import collections
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HB = os.environ.get("HB_PATH") or os.path.join(HERE, "..", "bin", "hb.py")
HB_ABS = os.path.abspath(HB)
WORK_ROOT = ".harness/artifacts/work"
WORK = "w1"
WORK_DIR = WORK_ROOT + "/" + WORK

CHECKS = {
    "version": 1,
    "runner": "pytest",
    "full_args": ["-q"],
    "timeout_seconds": 120,
    "test_globs": ["test_*.py", "conftest.py"],
}
TASK_A = {
    "id": "01",
    "title": "알파",
    "kind": "feature",
    "criteria": ["C1"],
    "allowed_files": ["alpha_mod_7731.py", "tests/test_alpha_7731.py"],
    "check_args": ["tests/test_alpha_7731.py"],
}
MESSAGE = "feat: 알파 기능"
MESSAGE_RULE = "Bash(git commit -m 'feat: 알파 기능')"
BRANCH = "feat/w1-values"
BRANCH_RULE = "Bash(git switch -c feat/w1-values)"
MESSAGE_SLOT = "<커밋 메시지>"
BRANCH_SLOT = "<작업 브랜치>"
SLOT_COMMIT = ["git", "commit", "-m", MESSAGE_SLOT]
SLOT_BRANCH = ["git", "switch", "-c", BRANCH_SLOT]
STAGES = ("plan", "eval", "review")  # 커밋 항목이 있는 세 단계

ENTRY_KEYS = ("who", "kind", "target", "why")
SAFE_PUNCT = "_-./:=@%+,"
RULE_SHAPE = re.compile(r"\A(Edit|Bash)\((.*)\)\Z", re.S)
BASH_BAD_CHARS = "()|<>;&$`\\\"!#~\n*?["

INDEX_RULE = "Edit(./.harness/artifacts/work/w1/INDEX.md)"
TASKS_JSON_RULE = "Edit(./.harness/artifacts/work/w1/tasks.json)"
TASKS_RULE = "Edit(./.harness/artifacts/work/w1/tasks/*.md)"
ADD_WORK_RULE = "Bash(git add .harness/artifacts/work/w1)"
TASK_COMMIT_TAIL = ["--", "alpha_mod_7731.py", "tests/test_alpha_7731.py", WORK_DIR]
TASK_COMMIT_RULE = ("Bash(git commit -m 'feat: 알파 기능' -- alpha_mod_7731.py tests/test_alpha_7731.py"
                    " .harness/artifacts/work/w1)")

# 규칙에 그대로 적는 글(안전한 글자만)과 작은따옴표로 싸는 글(빈칸이 든 것). 값은 규칙에 적히는 글자다
SAFE_TEXTS = {
    "wip": "wip",
    "feat/needs:v1.2,+a=b@c%": "feat/needs:v1.2,+a=b@c%",
    "권한_목록": "권한_목록",
    "feat: 권한 목록": "'feat: 권한 목록'",
    "a  b": "'a  b'",  # 낱말 안의 빈칸은 글자 그대로다
}
# 규칙으로 적을 수 없는 글과, 이유에 들어 있어야 하는 말 (rule_word_faults가 지금 내는 말이다)
PAREN, GLOB, OTHER = "닫는 괄호가 든 낱말", "글롭 글자가 든 낱말", "규칙으로 적을 수 없는 글자가 든 낱말"
UNSAFE_TEXTS = {
    "fix(a): b": PAREN,
    "끝)": PAREN,
    "feat: *": GLOB,
    "what?": GLOB,
    "[x] y": GLOB,
    "it's done": OTHER,
    'say "hi"': OTHER,
    "cost $HOME": OTHER,
    "run `id`": OTHER,
    "a; b": OTHER,
    "a && b": OTHER,
    "a | b": OTHER,
    "a > b": OTHER,
    "a\\b": OTHER,
    "wow!": OTHER,
    "line1\nline2": OTHER,
    "a\tb": OTHER,  # 탭은 빈칸이 아니다. 작은따옴표로 싸지 않는다
}
# 어느 단계에도 나오면 안 되는 넓은 규칙과, 손으로 적어 주면 넘치는 규칙
BROAD_RULES = ["Bash(git commit:*)", "Bash(git commit *)", "Bash(git commit -m *)", "Bash(git switch -c *)",
               "Bash(git switch:*)", "Bash(git:*)"]


def rule_word(word):
    """낱말을 규칙에 적는 글자. 안전한 글자만이면 그대로, 빈칸이 섞였으면 작은따옴표로 싼 것, 적을 수 없으면 None."""
    if not isinstance(word, str) or not word:
        return None
    if all(c.isalnum() or c in SAFE_PUNCT for c in word):
        return word
    if all(c.isalnum() or c in SAFE_PUNCT or c == " " for c in word):
        return "'%s'" % word
    return None


def four(entry):
    return [entry[k] for k in ENTRY_KEYS]


def is_commit(target):
    return isinstance(target, list) and target[:2] == ["git", "commit"]


def is_switch(target):
    return isinstance(target, list) and target[:2] == ["git", "switch"]


class NeedsValuesBase(unittest.TestCase):
    """가짜 저장소와 도우미. 테스트는 아래 묶음들에 있다."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="hb-needs-values-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.repo = os.path.abspath(self.root)
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.write(".gitignore", "logs/\n__pycache__/\n.pytest_cache/\n")
        self.write("conftest.py", "")
        self.write("alpha_mod_7731.py", "def add(a, b):\n    return a + b\n")
        self.write("tests/test_alpha_7731.py", "def test_add():\n    assert 1 + 2 == 3\n")
        self.write(".harness/docs/checks.json", json.dumps(CHECKS, ensure_ascii=False))
        self.write(WORK_DIR + "/tasks.json", json.dumps({"work": WORK, "tasks": [TASK_A]}, ensure_ascii=False))
        self.write(WORK_DIR + "/spec.md", "# 설명서\n\n상태: 확정\n")
        self.write(WORK_DIR + "/INDEX.md", "# 진행표\n\n상태: 확정\n")
        self.write(WORK_DIR + "/tasks/01-alpha.md", "# 01 알파\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "start")

    # --- 가짜 저장소 ---
    def git(self, *args):
        r = subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def repo_tree(self):
        """.git 밖의 모든 폴더 이름과 모든 파일의 내용."""
        files, folders = {}, []
        for base, dirnames, filenames in os.walk(self.root):
            if base == self.root and ".git" in dirnames:
                dirnames.remove(".git")
            rel = os.path.relpath(base, self.root)
            folders.append(rel)
            for name in filenames:
                with open(os.path.join(base, name), "rb") as f:
                    files[os.path.normpath(os.path.join(rel, name))] = f.read()
        return files, sorted(folders)

    def git_state(self):
        """커밋, 브랜치, 올려 둔 것(인덱스), 작업 트리의 상태."""
        return (self.git("rev-parse", "HEAD"), self.git("branch", "--list", "--all"), self.git("ls-files", "-s"),
                self.git("status", "--porcelain=v1", "--untracked-files=all", "--ignored"))

    # --- 프로그램 부르기 ---
    def hb(self, *args):
        """hb.py를 돌려 (종료 코드, 출력 마지막 줄의 JSON)을 낸다. 마지막 줄이 JSON 한 줄이 아니면 실패다.

        argparse가 모르는 옵션으로 끝난 경우(종료 값 2, 출력 없음)도 여기서 테스트 본문의 실패가 된다.
        """
        r = subprocess.run([sys.executable, HB, "--repo", self.root, *args], capture_output=True, text=True)
        try:
            out = json.loads(r.stdout.strip().splitlines()[-1])
        except (IndexError, ValueError):
            self.fail("hb가 판정을 내지 않음: rc=%s out=%r err=%r" % (r.returncode, r.stdout[-300:], r.stderr[-300:]))
        self.assertIsInstance(out, dict, out)
        return r.returncode, out

    def needs(self, stage, *args, work=WORK):
        return self.hb("needs", "--work", work, "--stage", stage, *args)

    def plain(self, stage, *args, work=WORK):
        """--format 없이 ok로 낸 출력 전체."""
        rc, out = self.needs(stage, *args, work=work)
        self.assertEqual((rc, out.get("verdict")), (0, "ok"), out)
        self.assertIsInstance(out.get("entries"), list, out)
        return out

    def claude(self, stage, *args, work=WORK):
        """--format claude로 ok로 낸 출력 전체. 세 칸의 모양까지 확인해서 돌려준다."""
        rc, out = self.needs(stage, *args, "--format", "claude", work=work)
        self.assertEqual((rc, out.get("verdict")), (0, "ok"), out)
        self.assertClaudeShape(out)
        return out

    def granted(self, stage, rules, *args, work=WORK):
        """받은 규칙들과 대조한 결과 (종료 코드, 출력). --granted는 맨 뒤에 준다."""
        return self.needs(stage, *args, "--format", "claude", "--granted", *rules, work=work)

    # --- 확인 ---
    def assertSame(self, got, want, note=None):
        """두 목록이 순서만 빼고 꼭 같다. 빠진 것과 넘친 것을 따로 보여 준다."""
        got_count = collections.Counter(json.dumps(x, ensure_ascii=False) for x in got)
        want_count = collections.Counter(json.dumps(x, ensure_ascii=False) for x in want)
        self.assertEqual({"빠진 것": sorted((want_count - got_count).elements()),
                          "넘친 것": sorted((got_count - want_count).elements())},
                         {"빠진 것": [], "넘친 것": []}, note)

    def assertStop(self, rc, out, note=None):
        self.assertNotEqual(rc, 0, (note, out))
        self.assertEqual(out.get("verdict"), "stop", (note, out))
        self.assertIsInstance(out.get("reason"), str, (note, out))
        self.assertTrue(out["reason"].strip(), (note, out))
        self.assertNotIn("entries", out, (note, out))  # 멈출 때는 쓸 수 있는 목록을 내지 않는다
        self.assertFalse(out.get("allowed"), (note, out))

    def assertGrantOk(self, rc, out, note=None):
        self.assertEqual((rc, out.get("verdict")), (0, "ok"), (note, out))
        self.assertEqual((out.get("missing"), out.get("extra")), ([], []), (note, out))

    def assertGrantStop(self, rc, out, missing, extra, note=None):
        """멈추고, 빠진 규칙과 넘친 규칙이 이름으로 꼭 맞게 나온다."""
        self.assertStop(rc, out, note)
        for key in ("missing", "extra"):
            self.assertIsInstance(out.get(key), list, (note, key, out))
        self.assertEqual({"missing": sorted(out["missing"]), "extra": sorted(out["extra"])},
                         {"missing": sorted(missing), "extra": sorted(extra)}, note)

    def assertClaudeShape(self, out):
        """세 칸의 모양: 규칙은 겹침 없는 Edit(...)나 Bash(...) 글자이고, unrendered는 목록의 항목에 이유가 붙은 것이다."""
        for key in ("entries", "tools", "allowed", "unrendered"):
            self.assertIsInstance(out.get(key), list, (key, out))
        self.assertEqual(len(out["allowed"]), len(set(out["allowed"])), out["allowed"])
        for rule in out["allowed"]:
            self.assertIsInstance(rule, str, rule)
            found = RULE_SHAPE.match(rule)
            self.assertTrue(found, "Edit(...)도 Bash(...)도 아닌 규칙: %r" % (rule,))
            if found.group(1) == "Bash":
                inner = found.group(2)
                self.assertEqual([c for c in BASH_BAD_CHARS if c in inner], [], rule)
                self.assertEqual(inner.count("'") % 2, 0, rule)
        listed = [four(e) for e in out["entries"]]
        for item in out["unrendered"]:
            self.assertIn(four(item), listed, item)
            self.assertIsInstance(item.get("reason"), str, item)
            self.assertTrue(item["reason"].strip(), item)

    def unrendered_targets(self, out):
        return [u["target"] for u in out["unrendered"]]

    def unrendered_of(self, out, target):
        """대상이 target인 unrendered 항목 하나."""
        found = [u for u in out["unrendered"] if u["target"] == target]
        self.assertEqual(len(found), 1, (target, out["unrendered"]))
        return found[0]

    def targets(self, out, pick):
        return [e["target"] for e in out["entries"] if pick(e["target"])]

    def swapped(self, entries, old, new):
        """entries에서 대상이 old인 항목의 대상만 new로 바꾼 목록. 그런 항목이 꼭 하나여야 한다."""
        self.assertEqual([e["target"] for e in entries].count(old), 1, (old, entries))
        return [dict(e, target=new) if e["target"] == old else e for e in entries]

    # --- 기대 글자 ---
    def hb_rule(self, tail):
        """하네스 명령의 규칙. tail은 하위 명령부터의 글자다."""
        texts = [rule_word(w) for w in (sys.executable, HB_ABS, self.repo)]
        self.assertNotIn(None, texts, "테스트를 돌리는 환경의 경로에 규칙으로 적을 수 없는 글자가 있음")
        return "Bash(%s %s --repo %s %s)" % (texts[0], texts[1], texts[2], tail)

    def base_rules(self, stage):
        """값을 하나도 주지 않았을 때 그 단계의 allowed (지금 글자 그대로)."""
        if stage == "plan":
            return ["Edit(./.harness/artifacts/work/w1/spec.md)", INDEX_RULE, TASKS_JSON_RULE, TASKS_RULE,
                    ADD_WORK_RULE, self.hb_rule("preflight --work w1")]
        if stage == "eval":
            return ["Edit(./.harness/artifacts/work/w1/eval-*.md)", INDEX_RULE, TASKS_JSON_RULE, TASKS_RULE,
                    "Bash(git status --porcelain)", "Bash(git rev-parse HEAD)", ADD_WORK_RULE,
                    self.hb_rule("changes --work w1")]
        return ["Edit(./.harness/artifacts/work/w1/review-*.md)", INDEX_RULE, TASKS_JSON_RULE, TASKS_RULE,
                "Bash(git rev-parse HEAD)", "Bash(git status --porcelain)", ADD_WORK_RULE,
                self.hb_rule("review --work w1")]

    def slot_targets(self, stage, message=True, branch=True):
        """값을 받지 못해 unrendered에 남는 대상들."""
        left = [SLOT_BRANCH] if stage == "plan" and branch else []
        return left + ([SLOT_COMMIT] if message else [])

    def full_args(self, stage):
        """그 단계에 줄 수 있는 값을 다 준 인자."""
        args = ("--commit-message", MESSAGE)
        return args + ("--branch", BRANCH) if stage == "plan" else args

    def full_rules(self, stage):
        rules = self.base_rules(stage) + [MESSAGE_RULE]
        return rules + [BRANCH_RULE] if stage == "plan" else rules


class NeedsStageCommitMessageCase(NeedsValuesBase):
    """C14: 계획·평가·검수 단계의 커밋에 --commit-message를 쓴다."""

    def test_c14_stage_commit_entry_is_git_commit_m_message_and_the_other_entries_are_unchanged(self):
        for stage in STAGES:
            before = self.plain(stage)["entries"]
            self.assertEqual(self.targets({"entries": before}, is_commit), [SLOT_COMMIT], stage)
            for message in (MESSAGE, "wip", "fix(a): b", "a; b"):
                out = self.plain(stage, "--commit-message", message)
                want = ["git", "commit", "-m", message]  # 경로 지정이 없다
                self.assertEqual(self.targets(out, is_commit), [want], (stage, message))
                # 커밋 항목의 대상만 바뀐다. 다른 항목, 순서, 누가·왜, 항목의 칸은 그대로다
                self.assertEqual(out["entries"], self.swapped(before, SLOT_COMMIT, want), (stage, message))
                for entry in out["entries"]:
                    self.assertEqual(sorted(entry), sorted(ENTRY_KEYS), (stage, entry))
                slots = [e["target"] for e in out["entries"] if isinstance(e["target"], list)
                         and MESSAGE_SLOT in e["target"]]
                self.assertEqual(slots, [], (stage, message))

    def test_c14_message_starting_with_a_dash_is_taken_in_the_equals_form(self):
        for stage in STAGES:
            out = self.plain(stage, "--commit-message=-wip 1")
            self.assertEqual(self.targets(out, is_commit), [["git", "commit", "-m", "-wip 1"]], stage)

    def test_c14_claude_rule_is_verbatim_for_safe_text_and_single_quoted_for_text_with_spaces(self):
        for stage in STAGES:
            for message, text in SAFE_TEXTS.items():
                out = self.claude(stage, "--commit-message", message)
                rule = "Bash(git commit -m %s)" % text
                self.assertSame(out["allowed"], self.base_rules(stage) + [rule], (stage, message))
                self.assertEqual([r for r in out["allowed"] if r.startswith("Bash(git commit")], [rule],
                                 (stage, message))
                # 남는 것은 계획 단계의 브랜치 자리뿐이다
                self.assertSame(self.unrendered_targets(out), self.slot_targets(stage, message=False),
                                (stage, message))

    def test_c14_claude_unsafe_message_is_unrendered_with_its_reason_and_gives_no_commit_rule(self):
        for stage in STAGES:
            for message, reason in UNSAFE_TEXTS.items():
                out = self.claude(stage, "--commit-message", message)
                target = ["git", "commit", "-m", message]
                item = self.unrendered_of(out, target)
                self.assertEqual((item["who"], item["kind"]), ("conductor", "run"), (stage, message))
                self.assertIn(reason, item["reason"], (stage, message))
                self.assertNotIn("자리 글자", item["reason"], (stage, message))  # 값은 받았다
                self.assertNotIn("받지 못함", item["reason"], (stage, message))
                self.assertSame(self.unrendered_targets(out),
                                self.slot_targets(stage, message=False) + [target], (stage, message))
                self.assertSame(out["allowed"], self.base_rules(stage), (stage, message))  # 다른 규칙은 그대로다
                self.assertEqual([r for r in out["allowed"] if "git commit" in r], [], (stage, message))

    def test_c14_without_message_or_with_empty_message_the_slot_stays_and_is_unrendered_as_now(self):
        reason = "값의 자리 글자가 든 명령 (<커밋 메시지>, 부를 때 정해지는 값)"
        for stage in STAGES:
            plain, out = self.plain(stage), self.claude(stage)
            self.assertEqual(self.targets(plain, is_commit), [SLOT_COMMIT], stage)
            for entry in plain["entries"]:  # 단계의 커밋 항목에 missing 같은 칸이 더해지지 않는다
                self.assertEqual(sorted(entry), sorted(ENTRY_KEYS), (stage, entry))
            self.assertSame(out["allowed"], self.base_rules(stage), stage)
            self.assertSame(self.unrendered_targets(out), self.slot_targets(stage), stage)
            self.assertEqual(self.unrendered_of(out, SLOT_COMMIT)["reason"], reason, stage)
            self.assertEqual([r for r in out["allowed"] if "git commit" in r or MESSAGE_SLOT in r], [], stage)
            # 빈 글은 주지 않은 것과 출력이 글자까지 같다
            for empty in (("--commit-message", ""), ("--commit-message=",)):
                self.assertEqual(self.plain(stage, *empty), plain, (stage, empty))
                self.assertEqual(self.claude(stage, *empty), out, (stage, empty))

    def test_c14_task_commit_keeps_its_paths_and_its_missing_commit_message_mark(self):
        # 할 일별 목록의 커밋은 지금 동작 그대로다
        out = self.claude("dev", "--task", "01", "--commit-message", MESSAGE)
        self.assertEqual(self.targets(out, is_commit), [["git", "commit", "-m", MESSAGE, *TASK_COMMIT_TAIL]])
        self.assertIn(TASK_COMMIT_RULE, out["allowed"])
        self.assertNotIn(MESSAGE_RULE, out["allowed"])  # 경로 없는 커밋 규칙은 할 일 목록에 없다
        self.assertEqual(out["unrendered"], [])
        for args in ((), ("--commit-message", "")):
            out = self.claude("dev", "--task", "01", *args)
            target = ["git", "commit", "-m", MESSAGE_SLOT, *TASK_COMMIT_TAIL]
            commits = [e for e in out["entries"] if is_commit(e["target"])]
            self.assertEqual([e["target"] for e in commits], [target], args)
            self.assertEqual(commits[0].get("missing"), "commit-message", args)
            self.assertIn("커밋 메시지를 받지 못함", self.unrendered_of(out, target)["reason"], args)
            self.assertEqual([r for r in out["allowed"] if "git commit" in r], [], args)


class NeedsPlanBranchCase(NeedsValuesBase):
    """C15: 계획 단계의 브랜치 만들기에 --branch를 쓴다."""

    def test_c15_plan_branch_entry_is_git_switch_c_name_and_the_other_entries_are_unchanged(self):
        before = self.plain("plan")["entries"]
        self.assertEqual(self.targets({"entries": before}, is_switch), [SLOT_BRANCH])
        for name in (BRANCH, "w1", "my branch", "feat/a(b)", "feat/*"):
            out = self.plain("plan", "--branch", name)
            want = ["git", "switch", "-c", name]
            self.assertEqual(self.targets(out, is_switch), [want], name)
            self.assertEqual(out["entries"], self.swapped(before, SLOT_BRANCH, want), name)
            for entry in out["entries"]:
                self.assertEqual(sorted(entry), sorted(ENTRY_KEYS), (name, entry))
            self.assertEqual(self.targets(out, is_commit), [SLOT_COMMIT], name)  # 커밋의 자리는 그대로 남는다

    def test_c15_claude_branch_rule_is_verbatim_for_safe_name_and_single_quoted_for_name_with_spaces(self):
        cases = {BRANCH: BRANCH, "w1": "w1", "feat/needs:v1.2,+a=b@c%": "feat/needs:v1.2,+a=b@c%",
                 "작업_브랜치": "작업_브랜치", "my branch": "'my branch'"}
        for name, text in cases.items():
            out = self.claude("plan", "--branch", name)
            rule = "Bash(git switch -c %s)" % text
            self.assertSame(out["allowed"], self.base_rules("plan") + [rule], name)
            self.assertEqual([r for r in out["allowed"] if "git switch" in r], [rule], name)
            self.assertSame(self.unrendered_targets(out), [SLOT_COMMIT], name)  # 남는 것은 커밋의 자리뿐이다

    def test_c15_claude_unsafe_branch_name_is_unrendered_with_its_reason_and_gives_no_switch_rule(self):
        cases = {"feat/a(b)": PAREN, "끝)": PAREN, "feat/*": GLOB, "what?": GLOB, "a[1]": GLOB,
                 "it's": OTHER, "a;b": OTHER, "a|b": OTHER, "$HOME": OTHER, "a\\b": OTHER, "a\tb": OTHER}
        for name, reason in cases.items():
            out = self.claude("plan", "--branch", name)
            target = ["git", "switch", "-c", name]
            item = self.unrendered_of(out, target)
            self.assertEqual((item["who"], item["kind"]), ("conductor", "run"), name)
            self.assertIn(reason, item["reason"], name)
            self.assertNotIn("자리 글자", item["reason"], name)
            self.assertSame(self.unrendered_targets(out), [target, SLOT_COMMIT], name)
            self.assertSame(out["allowed"], self.base_rules("plan"), name)
            self.assertEqual([r for r in out["allowed"] if "git switch" in r], [], name)

    def test_c15_without_branch_the_slot_stays_and_is_unrendered_as_now(self):
        out = self.claude("plan", "--commit-message", MESSAGE)
        self.assertEqual(self.targets(out, is_switch), [SLOT_BRANCH])
        self.assertSame(self.unrendered_targets(out), [SLOT_BRANCH])
        self.assertEqual(self.unrendered_of(out, SLOT_BRANCH)["reason"],
                         "값의 자리 글자가 든 명령 (<작업 브랜치>, 부를 때 정해지는 값)")
        self.assertEqual([r for r in out["allowed"] if "git switch" in r or BRANCH_SLOT in r], [])

    def test_c15_branch_in_a_stage_other_than_plan_or_empty_or_starting_with_a_dash_stops_each_for_its_own_reason(self):
        self.plain("plan", "--branch", BRANCH)  # 멈추지 않는 경우에는 낸다
        kinds = {
            "계획이 아닌 단계": [("dev", ("--branch", BRANCH)), ("dev", ("--task", "01", "--branch", BRANCH)),
                           ("eval", ("--branch", BRANCH)), ("review", ("--branch", BRANCH))],
            "빈 이름": [("plan", ("--branch", "")), ("plan", ("--branch=",))],
            "-로 시작하는 이름": [("plan", ("--branch=-x",)), ("plan", ("--branch=--force",)), ("plan", ("--branch=-",))],
        }
        reasons = {}
        for kind, calls in kinds.items():
            reasons[kind] = set()
            for stage, args in calls:
                for more in ((), ("--format", "claude"), ("--commit-message", MESSAGE)):
                    rc, out = self.needs(stage, *args, *more)
                    self.assertStop(rc, out, (kind, stage, args, more))
                    self.assertIn("--branch", out["reason"], (kind, stage, args))
                    reasons[kind].add(out["reason"])
        names = sorted(reasons)
        for i, one in enumerate(names):  # 이유가 경우마다 다르다
            for other in names[i + 1:]:
                self.assertEqual(sorted(reasons[one] & reasons[other]), [], (one, other))

    def test_c15_branch_is_checked_before_the_list_is_made(self):
        # 없는 할 일 번호는 목록을 만들다가 멈춘다. --branch 확인은 그보다 앞이다
        rc, late = self.needs("dev", "--task", "09")
        self.assertStop(rc, late)
        self.assertNotIn("--branch", late["reason"])
        rc, out = self.needs("dev", "--task", "09", "--branch", BRANCH)
        self.assertStop(rc, out)
        self.assertIn("--branch", out["reason"])
        self.assertNotEqual(out["reason"], late["reason"])


class NeedsValuesGrantedCase(NeedsValuesBase):
    """C16: 값을 다 준 계획·평가·검수 단계는 unrendered가 비고, allowed 그대로가 --granted 대조를 지난다."""

    def test_c16_stages_with_every_value_have_nothing_unrendered_and_their_allowed_is_granted_ok(self):
        for stage in STAGES:
            args = self.full_args(stage)
            out = self.claude(stage, *args)
            self.assertEqual(out["unrendered"], [], stage)
            self.assertSame(out["allowed"], self.full_rules(stage), stage)
            rc, got = self.granted(stage, out["allowed"], *args)
            self.assertGrantOk(rc, got, stage)
            self.assertEqual(got["allowed"], out["allowed"], stage)
            self.assertEqual(got["unrendered"], [], stage)
            rc, got = self.granted(stage, self.full_rules(stage), *args)  # 글자로 적은 규칙으로도 꼭 맞는다
            self.assertGrantOk(rc, got, stage)

    def test_c16_each_rule_left_out_stops_and_is_named_in_missing(self):
        for stage in STAGES:
            args = self.full_args(stage)
            allowed = self.claude(stage, *args)["allowed"]
            self.assertEqual(len(allowed), len(self.full_rules(stage)), stage)
            for rule in allowed:
                rc, out = self.granted(stage, [r for r in allowed if r != rule], *args)
                self.assertGrantStop(rc, out, [rule], [], (stage, rule))

    def test_c16_hand_written_rule_added_stops_and_is_named_in_extra(self):
        hands = BROAD_RULES + ["Bash(git commit -m <커밋 메시지>)", "Bash(git switch -c <작업 브랜치>)",
                               "Bash(git commit -m 'feat: 다른 글')", "Bash(git switch -c feat/other)", "Bash(git push)"]
        for stage in STAGES:
            args = self.full_args(stage)
            allowed = self.claude(stage, *args)["allowed"]
            for hand in hands:
                rc, out = self.granted(stage, allowed + [hand], *args)
                self.assertGrantStop(rc, out, [], [hand], (stage, hand))

    def test_c16_value_rules_given_without_the_values_are_extra_and_with_other_values_do_not_match(self):
        for stage in STAGES:
            rules = self.full_rules(stage)
            value_rules = [MESSAGE_RULE] + ([BRANCH_RULE] if stage == "plan" else [])
            rc, out = self.granted(stage, rules)  # 값을 주지 않고 부름: 그 규칙들은 목록에 없다
            self.assertGrantStop(rc, out, [], value_rules, stage)
            rc, out = self.granted(stage, rules, "--commit-message", "feat: 다른 글")
            self.assertGrantStop(rc, out, ["Bash(git commit -m 'feat: 다른 글')"], value_rules, stage)
        rc, out = self.granted("plan", self.full_rules("plan"), "--commit-message", MESSAGE, "--branch", "feat/other")
        self.assertGrantStop(rc, out, ["Bash(git switch -c feat/other)"], [BRANCH_RULE])

    def test_c16_no_stage_has_a_bash_rule_ending_with_a_star(self):
        calls = [(stage, args) for stage in STAGES for args in ((), self.full_args(stage))]
        calls += [("plan", ("--branch", "feat/*", "--commit-message", "feat: *")),
                  ("eval", ("--commit-message", "*")), ("review", ("--commit-message", "wip *")),
                  ("dev", ()), ("dev", ("--task", "01", "--commit-message", MESSAGE))]
        for stage, args in calls:
            out = self.claude(stage, *args)
            self.assertTrue(out["allowed"], (stage, args))
            for rule in out["allowed"]:
                if rule.startswith("Bash("):
                    self.assertNotIn("*", rule, (stage, args))
                    self.assertFalse(rule.endswith(":*)"), (stage, args, rule))
            for broad in BROAD_RULES:
                self.assertNotIn(broad, out["allowed"], (stage, args))

    def test_c16_values_change_no_file_branch_or_git_state_and_state_json_is_not_read(self):
        self.write("untracked_3158.txt", "새 파일\n")
        want = {stage: self.claude(stage, *self.full_args(stage)) for stage in STAGES}
        before = (self.repo_tree(), self.git_state())
        for stage in STAGES:
            self.plain(stage, *self.full_args(stage))
            self.claude(stage, *self.full_args(stage))
            rc, out = self.granted(stage, self.full_rules(stage), *self.full_args(stage))
            self.assertGrantOk(rc, out, stage)
        new = self.claude("plan", *self.full_args("plan"), work="brand-new-7")  # 없는 작업 폴더를 만들지 않는다
        self.assertEqual(new["unrendered"], [])
        self.assertIn(BRANCH_RULE, new["allowed"])
        self.assertIn(MESSAGE_RULE, new["allowed"])
        self.assertEqual((self.repo_tree(), self.git_state()), before)
        self.assertNotIn(BRANCH, self.git("branch", "--list", "--all"))  # 브랜치를 만들지 않는다
        self.assertFalse(os.path.exists(os.path.join(self.root, WORK_ROOT, "brand-new-7")))
        # 검사 기록이 없어도(위), 읽을 수 없는 글이어도 출력이 같다 (needs는 state.json에 기대지 않는다)
        self.write(WORK_DIR + "/state.json", "{읽을 수 없는 글")
        for stage in STAGES:
            self.assertEqual(self.claude(stage, *self.full_args(stage)), want[stage], stage)


class NeedsHelpCase(unittest.TestCase):
    """할 일 본문 "모양": needs --help가 --branch를 적고, --commit-message를 --task와 함께일 때만 쓰인다고 적지 않는다."""

    def test_c14_c15_help_names_branch_and_does_not_say_commit_message_is_only_for_a_task(self):
        r = subprocess.run([sys.executable, HB, "needs", "--help"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        text = " ".join(r.stdout.split())  # 줄바꿈으로 접힌 설명을 한 줄로
        self.assertIn("--commit-message", text)
        self.assertIn("--branch", text)
        self.assertNotIn("--task와 함께 줄 때만 쓰인다", text)


if __name__ == "__main__":
    unittest.main()
