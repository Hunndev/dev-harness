"""hb needs --format claude의 맨 위 파일 쓰기 규칙 테스트 (execution-handoff-fix 할 일 01, 완료 기준 C1, C2, C3).

상황마다 임시 git 저장소에 할 일 둘짜리 작업 폴더를 만들고, 실제 hb.py를 subprocess로 부른다.
needs는 검사를 돌리지 않으므로 pytest가 깔리지 않은 파이썬에서도 돈다.

이 테스트가 기대는 글자(진행표 "01 시작하기 전에: 격리 시험"에서 확인된 표기):
  슬래시가 없는 쓰기 경로(저장소 맨 위의 파일)   Edit(/<이름>). 가운데 빈칸(a b.py → Edit(/a b.py))도 이 꼴
                                                  예전 꼴 Edit(./<이름>)은 아래 폴더의 같은 이름 파일에도 맞으므로 내지 않는다
  글롭 글자(*, ?, [, ])가 든 쓰기 경로            슬래시가 있든 없든(*.py, file?.json, tests/*.py) allowed에 어느 꼴로도 없고
                                                  unrendered (이유에 "글롭이 든 쓰기 경로").
                                                  글롭이 폴더 이름에 맞으면 그 아래까지 열리기 때문이다
                                                  (execution-handoff-glob 설명서. Edit(/s*)로 sub/a.py 쓰기가 허용된 실측)
  슬래시가 든 경로의 가운데 빈칸(docs/a b.md)     지금 글자 그대로 Edit(./<경로>)
  슬래시가 든 쓰기 경로, 진행표, 변경 기록의 리디렉션 대상   지금 글자 그대로 Edit(./<경로>)
  중립 목록(entries의 target)                     바뀌지 않는다 (./도 /도 없는 저장소 기준 경로)
  규칙으로 적을 수 없는 글자가 든 맨 위 경로      지금처럼 unrendered (이유 포함)
  --granted 대조                                  글자 그대로. 예전 꼴을 받아 주는 갈래가 없다
확인된 표기가 절대 경로 꼴이 아니므로 설명서 예외 표의 "절대 경로 꼴" 줄은 여기서 보지 않는다.
하네스 명령과 테스트 명령의 앞머리(파이썬, hb.py, 저장소의 경로)는 돌리는 환경의 것이라, 기대 글자에 그 값을 끼워 넣는다.
실행: <python> -m pytest tests/test_hb_needs_claude_root.py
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
INDEX = WORK_DIR + "/INDEX.md"

CHECKS = {
    "version": 1,
    "runner": "pytest",
    "full_args": ["-q"],
    "timeout_seconds": 120,
    "test_globs": ["test_*.py", "conftest.py"],
}
TOP = "README.md"  # 저장소 맨 위의 파일. 가짜 저장소에는 아래 폴더의 같은 이름 파일(sub/README.md)도 있다
DEEP = "lib/deep_mod_6624.py"
TEST_ARG = "tests/test_deep_6624.py"
# 맨 위 파일 하나와 깊은 파일 하나가 함께 든 할 일
TASK_ROOT = {
    "id": "01",
    "title": "맨 위",
    "kind": "bug",
    "criteria": ["C1"],
    "allowed_files": [TOP, DEEP],
    "check_args": [TEST_ARG],
}
TASK_OTHER = {
    "id": "02",
    "title": "다른 것",
    "kind": "bug",
    "criteria": ["C2"],
    "allowed_files": ["lib/other_8812.py"],
    "check_args": ["tests/test_other_8812.py"],
}
MESSAGE = "fix: 맨 위 파일"

ENTRY_KEYS = ("who", "kind", "target", "why")
SAFE_PUNCT = "_-./:=@%+,"
RULE_SHAPE = re.compile(r"\A(Edit|Bash)\((.*)\)\Z", re.S)

# --- 고정된 글자로 적은 기대 규칙 ---
TOP_RULE = "Edit(/README.md)"
OLD_TOP_RULE = "Edit(./README.md)"
DEEP_RULE = "Edit(./lib/deep_mod_6624.py)"
INDEX_RULE = "Edit(./.harness/artifacts/work/w1/INDEX.md)"
LOG_RULE = "Edit(./.harness/artifacts/work/w1/logs/01-impl-diff.log)"
ADD_WORK_RULE = "Bash(git add .harness/artifacts/work/w1)"
GIT_READ_RULES = ["Bash(git status)", "Bash(git log -1 --oneline)", "Bash(git diff --cached --name-only)"]
REVIEW_GUARD_RULES = [
    "Bash(git diff HEAD)",
    "Bash(shasum)",
    "Bash(git status --porcelain)",
    "Bash(git ls-files -o --exclude-standard -z)",
    "Bash(xargs -0 shasum)",
]
# 실행 항목의 낱말에는 맨 위 파일도 ./나 / 없이 그대로 든다
ROOT_ADD = "Bash(git add README.md lib/deep_mod_6624.py)"
ROOT_DIFF = "Bash(git diff HEAD -- README.md lib/deep_mod_6624.py)"
ROOT_COMMIT = "Bash(git commit -m 'fix: 맨 위 파일' -- README.md lib/deep_mod_6624.py .harness/artifacts/work/w1)"

# 슬래시가 없는 가운데 빈칸 이름 (격리 시험 6에서 확인됨). 규칙은 Edit(/<이름>) 그대로다
GLOB_TOP = "*.py"
SPACE_TOP = "a b_6624.py"
SPACE_TOP_RULE = "Edit(/a b_6624.py)"
SPACE_OLD_RULE = "Edit(./a b_6624.py)"
# 슬래시가 없는 글롭 이름 (*, ?, [). 규칙이 아니라 unrendered (글롭이 폴더 이름에 맞으면 그 아래까지 열린다)
QMARK_TOP = "file?_6624.json"
BRACKET_TOP = "a[1]_6624.py"
GLOB_TOPS = [GLOB_TOP, QMARK_TOP, BRACKET_TOP]
GLOB_REASON = "글롭이 든 쓰기 경로"
OLD_GLOB_REASONS = ("맨 위 경로의 글롭 표기 미확인", "맨 위 경로의 글롭과 빈칸이 함께 든 표기 미확인")
# 글롭 이름 셋, 가운데 빈칸 이름, 깊은 파일이 함께 든 할 일
GLOB_FILES = [GLOB_TOP, QMARK_TOP, BRACKET_TOP, SPACE_TOP, DEEP]

# 규칙으로 적을 수 없는 글자가 든 맨 위 이름과, 이유에 있어야 하는 글. 모두 "bad_6624"가 든다
BAD_TOP_NAMES = {
    "세미콜론": ("a;bad_6624.py", ";"),
    "파이프": ("a|bad_6624.py", "|"),
    "달러": ("$bad_6624.py", "$"),
    "여는 괄호와 닫는 괄호": ("odd(1)bad_6624.py", "괄호"),
    "닫는 괄호만": ("odd)bad_6624.py", "닫는 괄호"),
    "역슬래시": ("a\\bad_6624.py", "역슬래시"),
    "!로 시작": ("!bad_6624.py", "!"),
    "끝 빈칸": ("trail_bad_6624.py ", "빈칸"),
    "맨 앞 빈칸": (" lead_bad_6624.py", "빈칸"),
}


def rule_word(word):
    """낱말을 규칙에 적는 글자. 안전한 글자만이면 그대로, 빈칸이 섞였으면 작은따옴표로 싼 것, 적을 수 없으면 None."""
    if not isinstance(word, str) or not word:
        return None
    if all(c.isalnum() or c in SAFE_PUNCT for c in word):
        return word
    if all(c.isalnum() or c in SAFE_PUNCT or c == " " for c in word):
        return "'%s'" % word
    return None


def edit_rule(path):
    """쓰기 경로 하나의 규칙 글자 (확인된 표기). 슬래시가 든 경로는 Edit(./<경로>), 없는 경로는 Edit(/<이름>)."""
    return ("Edit(./%s)" if "/" in path else "Edit(/%s)") % path


def rules_of(entry):
    """unrendered에 없는 항목 하나가 내야 하는 규칙들. 적을 수 없는 부분이 있으면 None.

    그런 항목의 "|"와 ">"는 목록이 구조로 낸 낱말이다 (이 파일의 할 일에는 값으로 든 "|", ">"가 없다.
    "a|bad_6624.py"처럼 낱말 속에 든 것은 낱말 전체가 적을 수 없는 것이 된다).
    """
    if entry["kind"] == "write":
        return [edit_rule(entry["target"])]
    if entry["kind"] != "run":
        return []
    words, rules = list(entry["target"]), []
    if ">" in words:
        at = words.index(">")
        tail = words[at + 1:]
        if len(tail) != 1 or rule_word(tail[0]) != tail[0]:
            return None
        rules.append(edit_rule(tail[0]))
        words = words[:at]
    part = []
    for word in words + ["|"]:
        if word != "|":
            part.append(word)
            continue
        texts = [rule_word(w) for w in part]
        if not texts or None in texts:
            return None
        rules.append("Bash(%s)" % " ".join(texts))
        part = []
    return rules


def four(entry):
    return [entry[k] for k in ENTRY_KEYS]


class NeedsClaudeRootBase(unittest.TestCase):
    """가짜 저장소와 도우미. 테스트는 아래 묶음들에 있다."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="hb-needs-root-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.repo = os.path.abspath(self.root)
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.write(".gitignore", "logs/\n__pycache__/\n.pytest_cache/\n")
        self.write("conftest.py", "")
        self.write(TOP, "# 맨 위\n")
        self.write("sub/README.md", "# 아래 폴더의 같은 이름 파일 (할 일에 없다)\n")
        self.write(DEEP, "def f():\n    return 1\n")
        self.write(TEST_ARG, "def test_f():\n    assert 1 == 1\n")
        self.write(".harness/docs/checks.json", json.dumps(CHECKS, ensure_ascii=False))
        self.set_tasks(TASK_ROOT, TASK_OTHER)
        self.write(WORK_DIR + "/spec.md", "# 설명서\n\n상태: 확정\n")
        self.write(INDEX, "# 진행표\n\n상태: 확정\n")
        self.write(WORK_DIR + "/tasks/01-root.md", "# 01 맨 위\n")
        self.write(WORK_DIR + "/tasks/02-other.md", "# 02 다른 것\n")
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

    def set_tasks(self, *tasks):
        self.write(WORK_DIR + "/tasks.json", json.dumps({"work": WORK, "tasks": list(tasks)}, ensure_ascii=False))

    def set_root_files(self, files):
        self.set_tasks(dict(TASK_ROOT, allowed_files=list(files)), TASK_OTHER)

    # --- 프로그램 부르기 ---
    def hb(self, *args):
        """hb.py를 돌려 (종료 코드, 출력 마지막 줄의 JSON)을 낸다. 마지막 줄이 JSON 한 줄이 아니면 실패다."""
        r = subprocess.run([sys.executable, HB, "--repo", self.root, *args], capture_output=True, text=True)
        try:
            out = json.loads(r.stdout.strip().splitlines()[-1])
        except (IndexError, ValueError):
            self.fail("hb가 판정을 내지 않음: rc=%s out=%r err=%r" % (r.returncode, r.stdout[-300:], r.stderr[-300:]))
        self.assertIsInstance(out, dict, out)
        return r.returncode, out

    def needs(self, *args):
        return self.hb("needs", "--work", WORK, "--stage", "dev", "--task", "01", *args)

    def plain(self, *args):
        """--format 없이 ok로 낸 출력 전체."""
        rc, out = self.needs(*args)
        self.assertEqual((rc, out.get("verdict")), (0, "ok"), out)
        self.assertTrue(out.get("entries"), out)
        return out

    def claude(self, *args):
        """--format claude로 ok로 낸 출력 전체. 모양과 중립 목록과의 짝을 확인해서 돌려준다."""
        rc, out = self.needs(*args, "--format", "claude")
        self.assertEqual((rc, out.get("verdict")), (0, "ok"), out)
        self.assertClaudeShape(out)
        return out

    def granted(self, rules, *args):
        """받은 규칙들과 대조한 결과 (종료 코드, 출력). --granted는 맨 뒤에 준다."""
        return self.needs(*(args or ("--commit-message", MESSAGE)), "--format", "claude", "--granted", *rules)

    # --- 확인 ---
    def assertSame(self, got, want, note=None):
        """두 목록이 순서만 빼고 꼭 같다(같은 것이 두 번 나오면 두 번으로 센다)."""
        got_count = collections.Counter(json.dumps(x, ensure_ascii=False) for x in got)
        want_count = collections.Counter(json.dumps(x, ensure_ascii=False) for x in want)
        self.assertEqual({"빠진 것": sorted((want_count - got_count).elements()),
                          "넘친 것": sorted((got_count - want_count).elements())},
                         {"빠진 것": [], "넘친 것": []}, note)

    def assertEditText(self, rule):
        """Edit 규칙 하나의 글자: Edit(./<슬래시가 든 경로>)이거나 Edit(/<슬래시가 없는 이름>)이다."""
        found = RULE_SHAPE.match(rule)
        self.assertTrue(found and found.group(1) == "Edit", rule)
        inner = found.group(2)
        if inner.startswith("./"):
            self.assertIn("/", inner[2:], "맨 위의 이름이 Edit(./<이름>)으로 나옴: %r" % (rule,))
        else:
            self.assertTrue(inner.startswith("/") and not inner.startswith("//"), rule)
            self.assertNotIn("/", inner[1:], "슬래시가 든 경로가 Edit(/<경로>)로 나옴: %r" % (rule,))
            self.assertTrue(inner[1:], rule)

    def assertClaudeShape(self, out):
        """allowed에 겹침이 없고, Edit 규칙의 꼴이 맞고, allowed가 unrendered에 없는 항목들의 규칙과 꼭 맞는다."""
        for key in ("entries", "tools", "allowed", "unrendered"):
            self.assertIsInstance(out.get(key), list, (key, out))
        entries, allowed, unrendered = out["entries"], out["allowed"], out["unrendered"]
        self.assertEqual(len(allowed), len(set(allowed)), sorted(allowed))
        for rule in allowed:
            self.assertIsInstance(rule, str, rule)
            self.assertTrue(RULE_SHAPE.match(rule), rule)
            if rule.startswith("Edit("):
                self.assertEditText(rule)
        left = collections.Counter()
        for item in unrendered:
            self.assertIsInstance(item.get("reason"), str, item)
            self.assertTrue(item["reason"].strip(), item)
            left[json.dumps(four(item), ensure_ascii=False)] += 1
        entry_count = collections.Counter(json.dumps(four(e), ensure_ascii=False) for e in entries)
        self.assertEqual(sorted((left - entry_count).elements()), [], "목록에 없는 항목이 unrendered에 있음")
        want = []
        for entry in entries:
            if entry["kind"] not in ("write", "run") or json.dumps(four(entry), ensure_ascii=False) in left:
                continue
            rules = rules_of(entry)
            self.assertIsNotNone(rules, "규칙으로 적을 수 없는 낱말이 든 항목이 unrendered에 없음: %r" % (entry,))
            want += rules
        self.assertSame(allowed, sorted(set(want)), "allowed가 unrendered에 없는 항목들의 규칙과 다름")

    def assertGrantStop(self, rc, out, missing, extra, note=None):
        """멈추고(종료 값 0 아님), 빠진 규칙과 넘친 규칙이 꼭 맞게 나온다. 쓸 수 있는 목록은 내지 않는다."""
        self.assertNotEqual(rc, 0, (note, out))
        self.assertEqual(out.get("verdict"), "stop", (note, out))
        self.assertNotIn("entries", out, (note, out))
        for key in ("missing", "extra"):
            self.assertIsInstance(out.get(key), list, (note, key, out))
        self.assertEqual({"missing": sorted(out["missing"]), "extra": sorted(out["extra"])},
                         {"missing": sorted(missing), "extra": sorted(extra)}, note)

    def assertGrantOk(self, rc, out, note=None):
        self.assertEqual((rc, out.get("verdict")), (0, "ok"), (note, out))
        self.assertEqual((out.get("missing"), out.get("extra")), ([], []), (note, out))

    def unrendered_targets(self, out, kind=None):
        return [u["target"] for u in out["unrendered"] if kind is None or u["kind"] == kind]

    def edit_rules(self, out):
        return [r for r in out["allowed"] if r.startswith("Edit(")]

    def old_top_rules(self, out):
        """allowed에서 예전 꼴 Edit(./<슬래시가 없는 이름>)인 규칙들."""
        return [r for r in self.edit_rules(out) if r.startswith("Edit(./") and "/" not in r[len("Edit(./"):]]

    # --- 기대 글자 ---
    def env_words(self):
        texts = [rule_word(w) for w in (sys.executable, HB_ABS, self.repo)]
        self.assertNotIn(None, texts, "테스트를 돌리는 환경의 경로에 규칙으로 적을 수 없는 글자가 있음")
        return texts

    def hb_rule(self, tail):
        python, program, repo = self.env_words()
        return "Bash(%s %s --repo %s %s)" % (python, program, repo, tail)

    def common_rules(self):
        """할 일 01에서 파일 낱말이 들지 않은 규칙들: 진행표, 테스트 명령, 하네스 명령 여섯, git 읽기, 검토 앞뒤, 작업 폴더 올리기."""
        return ([INDEX_RULE, "Bash(%s -m pytest %s)" % (self.env_words()[0], TEST_ARG)]
                + [self.hb_rule(t) for t in (
                    "preflight --work w1 --task 01", "check --work w1 --task 01 --phase red",
                    "check --work w1 --task 01 --phase green", "done --work w1 --task 01",
                    "setup-fix --work w1 --task 01 --phase before", "setup-fix --work w1 --task 01 --phase after")]
                + GIT_READ_RULES + REVIEW_GUARD_RULES + [ADD_WORK_RULE])

    def want_root_task(self):
        """맨 위 파일 하나와 깊은 파일 하나가 든 할 일 01의 규칙 전체 (커밋 메시지 MESSAGE). 23개."""
        return [TOP_RULE, DEEP_RULE, LOG_RULE, ROOT_ADD, ROOT_DIFF, ROOT_COMMIT] + self.common_rules()

    def file_run_targets(self, files):
        """할 일 01에서 파일 낱말이 든 실행 항목 셋의 대상: 올리기, 변경 기록 뜨기, 커밋."""
        return [
            ["git", "add", *files],
            ["git", "diff", "HEAD", "--", *files, ">", WORK_DIR + "/logs/01-impl-diff.log"],
            ["git", "commit", "-m", MESSAGE, "--", *files, WORK_DIR],
        ]


class RootWriteRuleCase(NeedsClaudeRootBase):
    """C1: 맨 위 파일은 Edit(/<이름>), 슬래시가 든 경로와 진행표·변경 기록은 Edit(./<경로>) 그대로. 중립 목록은 그대로."""

    def test_c1_top_file_is_a_slash_rule_and_deep_file_index_and_log_keep_dot_slash_rules(self):
        out = self.claude("--commit-message", MESSAGE)
        want = self.want_root_task()
        self.assertEqual(len(want), 23)
        self.assertSame(out["allowed"], want)
        self.assertEqual(out["unrendered"], [])
        self.assertEqual(out["allowed"].count(TOP_RULE), 1)
        self.assertNotIn(OLD_TOP_RULE, out["allowed"])  # 아래 폴더의 같은 이름 파일(sub/README.md)에도 맞는 꼴
        self.assertEqual(self.old_top_rules(out), [])
        # Edit 규칙은 꼭 넷: 맨 위 파일, 깊은 파일, 진행표, 변경 기록. 뒤의 셋은 지금 글자 그대로다
        self.assertSame(self.edit_rules(out), [TOP_RULE, DEEP_RULE, INDEX_RULE, LOG_RULE])
        for rule in (DEEP_RULE, INDEX_RULE, LOG_RULE):
            self.assertEqual(out["allowed"].count(rule), 1, rule)
        self.assertNotIn("Edit(/lib/deep_mod_6624.py)", out["allowed"])
        # 할 일에 없는 아래 폴더의 같은 이름 파일을 가리키는 규칙은 없다
        self.assertEqual([r for r in out["allowed"] if "sub/README" in r], [])
        # 실행 항목의 낱말은 그대로다 (맨 위 파일도 ./나 / 없이)
        for rule in (ROOT_ADD, ROOT_DIFF, ROOT_COMMIT):
            self.assertEqual(out["allowed"].count(rule), 1, rule)
        self.assertEqual([r for r in out["allowed"] if r.startswith("Bash(") and "/README.md" in r], [])

    def test_c1_same_name_at_the_top_and_in_a_folder_are_two_different_rules(self):
        self.set_root_files([TOP, "docs/README.md"])
        out = self.claude("--commit-message", MESSAGE)
        self.assertEqual(out["allowed"].count(TOP_RULE), 1)
        self.assertEqual(out["allowed"].count("Edit(./docs/README.md)"), 1)
        self.assertNotIn(OLD_TOP_RULE, out["allowed"])
        self.assertNotIn("Edit(/docs/README.md)", out["allowed"])
        self.assertSame(self.edit_rules(out), [TOP_RULE, "Edit(./docs/README.md)", INDEX_RULE, LOG_RULE])
        self.assertEqual(out["unrendered"], [])
        # 깊은 쪽만 든 할 일에는 맨 위 꼴의 규칙이 하나도 없다 (깊은 경로의 규칙은 지금 글자 그대로)
        self.set_root_files(["docs/README.md"])
        out = self.claude("--commit-message", MESSAGE)
        self.assertSame(self.edit_rules(out), ["Edit(./docs/README.md)", INDEX_RULE, LOG_RULE])
        self.assertEqual([r for r in self.edit_rules(out) if not r.startswith("Edit(./")], [])

    def test_c1_neutral_list_is_the_same_with_and_without_format_claude(self):
        cases = (
            ("맨 위와 깊은 파일", [TOP, DEEP], ("--commit-message", MESSAGE)),
            ("맨 위와 깊은 파일, 커밋 메시지 없음", [TOP, DEEP], ()),
            ("글롭과 빈칸", GLOB_FILES, ("--commit-message", MESSAGE)),
        )
        for label, files, args in cases:
            self.set_root_files(files)
            plain = self.plain(*args)
            out = self.claude(*args)
            self.assertEqual(out["entries"], plain["entries"], label)
            self.assertEqual(self.plain(*args)["entries"], plain["entries"], label)  # 부른 뒤에도 그대로다
            # 쓰기 항목의 대상은 ./도 /도 없는 저장소 기준 경로 그대로다
            writes = [e["target"] for e in plain["entries"] if e["kind"] == "write"]
            self.assertEqual(writes, list(files) + [INDEX], label)
            self.assertEqual([w for w in writes if w.startswith("./") or w.startswith("/")], [], label)
            # 같은 출력의 규칙에서는 맨 위 파일이 Edit(/<이름>)이다.
            # 맨 위 글롭(*, ?, [)은 어느 꼴로도 규칙이 없고 unrendered다
            for path in files:
                if "/" in path:
                    continue
                self.assertNotIn("Edit(./%s)" % path, out["allowed"], (label, path))
                if path in GLOB_TOPS:
                    self.assertNotIn("Edit(/%s)" % path, out["allowed"], (label, path))
                    self.assertIn(path, self.unrendered_targets(out, "write"), (label, path))
                else:
                    self.assertIn("Edit(/%s)" % path, out["allowed"], (label, path))


class RootGlobSpaceCase(NeedsClaudeRootBase):
    """C2: 슬래시가 없는 가운데 빈칸 이름은 확인된 표기의 규칙. 글롭 글자(*, ?, [, ])가 든 경로(슬래시가 있든 없든)와
    규칙으로 적을 수 없는 글자가 든 맨 위 이름은 unrendered."""

    def assertGlobWrite(self, out, path, note=None):
        """글롭 경로 path의 쓰기 항목이 unrendered에 꼭 하나 있고 이유가 맞으며, allowed에는 어느 꼴로도 없다."""
        found = [u for u in out["unrendered"] if u["kind"] == "write" and u["target"] == path]
        self.assertEqual(len(found), 1, (note, path, out["unrendered"]))
        self.assertEqual(found[0]["who"], "implementer", (note, found[0]))
        self.assertIn(GLOB_REASON, found[0]["reason"], (note, found[0]))
        for old in OLD_GLOB_REASONS:
            self.assertNotIn(old, found[0]["reason"], (note, found[0]))
        self.assertNotIn("Edit(/%s)" % path, out["allowed"], (note, path))
        self.assertNotIn("Edit(./%s)" % path, out["allowed"], (note, path))
        self.assertNotIn("Edit(//%s)" % path, out["allowed"], (note, path))
        self.assertEqual([r for r in self.edit_rules(out) if path in r], [], (note, path))

    def test_c2_top_inner_space_is_a_slash_rule_and_top_globs_are_unrendered(self):
        self.set_root_files(GLOB_FILES)
        out = self.claude("--commit-message", MESSAGE)
        # 가운데 빈칸은 Edit(/<이름>) 규칙이다
        self.assertEqual(out["allowed"].count(SPACE_TOP_RULE), 1)
        self.assertNotIn(SPACE_OLD_RULE, out["allowed"])
        self.assertEqual(self.old_top_rules(out), [])
        # *, ?, [ 는 규칙이 아니라 unrendered다
        for path in GLOB_TOPS:
            self.assertGlobWrite(out, path)
        self.assertSame(self.unrendered_targets(out, "write"), GLOB_TOPS)
        # 글롭 글자가 든 낱말 때문에 올리기, 변경 기록 뜨기, 커밋은 지금처럼 unrendered다
        self.assertSame(self.unrendered_targets(out), GLOB_TOPS + self.file_run_targets(GLOB_FILES))
        self.assertSame(out["allowed"], [SPACE_TOP_RULE, DEEP_RULE] + self.common_rules())
        self.assertNotIn(LOG_RULE, out["allowed"])

    def test_c2_top_name_with_a_glob_character_is_unrendered_and_other_writes_stay_rules(self):
        cases = {
            "별표": "*_6624.py",
            "물음표": QMARK_TOP,
            "대괄호": BRACKET_TOP,
            "닫는 대괄호만": "b]_6624.py",
            "별표와 물음표": "*?_6624.py",
            "별표와 대괄호": "*[ab]_6624.py",
            "별표 둘": "**_6624.md",
            "별표와 빈칸": "a *_6624.py",
        }
        for label, path in cases.items():
            self.assertNotIn("/", path, label)  # 모두 맨 위의 이름이다
            self.set_root_files([TOP, path, DEEP])
            out = self.claude("--commit-message", MESSAGE)
            self.assertGlobWrite(out, path, label)
            self.assertEqual(self.unrendered_targets(out, "write"), [path], label)
            # 같은 할 일의 다른 쓰기는 그대로 규칙이다. 맨 위 파일은 새 표기, 깊은 파일과 진행표는 지금 글자 그대로
            self.assertEqual(out["allowed"].count(TOP_RULE), 1, label)
            self.assertNotIn(OLD_TOP_RULE, out["allowed"], label)
            self.assertEqual(out["allowed"].count(DEEP_RULE), 1, label)
            self.assertEqual(out["allowed"].count(INDEX_RULE), 1, label)
            self.assertEqual(self.old_top_rules(out), [], label)
            for rule in self.common_rules():
                self.assertIn(rule, out["allowed"], (label, rule))

    def test_c2_deep_glob_paths_are_unrendered_and_deep_inner_space_keeps_its_dot_slash_rule(self):
        # 슬래시가 든 경로의 글롭(*, ?, [)도 규칙이 아니라 unrendered다. 가운데 빈칸은 지금 글자 그대로 Edit(./<경로>)
        deep_globs = ["tests/*.py", "data/file?_6624.json", "lib/a[1]_6624.py"]
        files = [TOP] + deep_globs + ["docs/a b_6624.md"]
        self.set_root_files(files)
        out = self.claude("--commit-message", MESSAGE)
        for path in deep_globs:
            self.assertGlobWrite(out, path)
        self.assertSame(self.unrendered_targets(out, "write"), deep_globs)
        self.assertSame(self.edit_rules(out), [TOP_RULE, "Edit(./docs/a b_6624.md)", INDEX_RULE])

    def test_c2_top_name_with_an_inner_space_alone_is_a_slash_rule_and_commands_keep_quoted_words(self):
        files = [SPACE_TOP, DEEP]
        self.set_root_files(files)
        out = self.claude("--commit-message", MESSAGE)
        self.assertEqual(out["unrendered"], [])
        want = ["Edit(/a b_6624.py)", DEEP_RULE, LOG_RULE,
                "Bash(git add 'a b_6624.py' lib/deep_mod_6624.py)",
                "Bash(git diff HEAD -- 'a b_6624.py' lib/deep_mod_6624.py)",
                "Bash(git commit -m 'fix: 맨 위 파일' -- 'a b_6624.py' lib/deep_mod_6624.py .harness/artifacts/work/w1)",
                ] + self.common_rules()
        self.assertEqual(len(want), 23)
        self.assertSame(out["allowed"], want)
        self.assertNotIn("Edit(./a b_6624.py)", out["allowed"])
        self.assertNotIn("Edit(/'a b_6624.py')", out["allowed"])  # 쓰기 규칙의 경로는 따옴표로 싸지 않는다

    def test_c2_top_name_with_characters_not_writable_in_a_rule_is_still_unrendered_with_a_reason(self):
        for label, (bad, reason_has) in BAD_TOP_NAMES.items():
            self.assertIn("bad_6624", bad, label)
            self.assertNotIn("/", bad, label)  # 모두 맨 위의 이름이다
            files = [TOP, bad, DEEP]
            self.set_root_files(files)
            out = self.claude("--commit-message", MESSAGE)
            found = [u for u in out["unrendered"] if u["kind"] == "write"]
            self.assertEqual([u["target"] for u in found], [bad], label)
            self.assertEqual(found[0]["who"], "implementer", label)
            self.assertIn(reason_has, found[0]["reason"], (label, found[0]))
            # 그 이름의 쓰기 규칙은 어느 꼴로도 없다
            self.assertEqual([r for r in self.edit_rules(out) if "bad_6624" in r], [], label)
            self.assertNotIn("Edit(/%s)" % bad, out["allowed"], label)
            self.assertNotIn("Edit(./%s)" % bad, out["allowed"], label)
            # 같은 할 일의 다른 쓰기는 그대로 규칙이다. 맨 위 파일은 새 표기, 깊은 파일은 지금 글자 그대로
            self.assertEqual(out["allowed"].count(TOP_RULE), 1, label)
            self.assertNotIn(OLD_TOP_RULE, out["allowed"], label)
            self.assertEqual(out["allowed"].count(DEEP_RULE), 1, label)
            self.assertEqual(out["allowed"].count(INDEX_RULE), 1, label)
            for rule in self.common_rules():
                self.assertIn(rule, out["allowed"], (label, rule))


class RootGrantedCase(NeedsClaudeRootBase):
    """C3: --granted는 글자 그대로 견준다. 예전 꼴 Edit(./<맨 위 이름>)은 받아 주지 않는다."""

    def test_c3_granting_the_old_dot_slash_rule_of_the_top_file_stops_with_missing_and_extra(self):
        want = self.want_root_task()
        old = [OLD_TOP_RULE if r == TOP_RULE else r for r in want]
        self.assertEqual(len(old), 23)
        rc, out = self.granted(old)
        self.assertGrantStop(rc, out, [TOP_RULE], [OLD_TOP_RULE], "새 규칙 대신 예전 꼴")
        self.assertEqual(out["missing"], [TOP_RULE])
        self.assertEqual(out["extra"], [OLD_TOP_RULE])
        # 새 규칙과 예전 꼴을 함께 줘도 예전 꼴은 넘친다
        rc, out = self.granted(want + [OLD_TOP_RULE])
        self.assertGrantStop(rc, out, [], [OLD_TOP_RULE], "새 규칙과 예전 꼴을 함께")

    def test_c3_granting_the_old_form_of_the_top_space_rule_or_any_top_glob_rule_stops(self):
        self.set_root_files(GLOB_FILES)
        allowed = [SPACE_TOP_RULE, DEEP_RULE] + self.common_rules()
        rc, out = self.granted([SPACE_OLD_RULE if r == SPACE_TOP_RULE else r for r in allowed])
        self.assertGrantStop(rc, out, [SPACE_TOP_RULE], [SPACE_OLD_RULE], SPACE_TOP)
        rc, out = self.granted(["Edit(./*.py)", SPACE_OLD_RULE, DEEP_RULE] + self.common_rules())
        self.assertGrantStop(rc, out, [SPACE_TOP_RULE], ["Edit(./*.py)", SPACE_OLD_RULE], "둘 모두 예전 꼴")
        # 맨 위 글롭의 규칙은 어느 꼴로 줘도 넘친다 (예전에 규칙이던 Edit(/*.py)도)
        for path in GLOB_TOPS:
            for given in ("Edit(./%s)" % path, "Edit(/%s)" % path):
                rc, out = self.granted(allowed + [given])
                self.assertGrantStop(rc, out, [], [given], (path, given))

    def test_c3_granting_the_new_rules_exactly_is_ok_with_empty_missing_and_extra(self):
        want = self.want_root_task()
        rc, out = self.granted(want)
        self.assertGrantOk(rc, out, "맨 위와 깊은 파일")
        self.assertClaudeShape(out)
        self.assertSame(out["allowed"], want)
        self.assertEqual(out["entries"], self.plain("--commit-message", MESSAGE)["entries"])
        rc, out = self.granted(list(reversed(want)))
        self.assertGrantOk(rc, out, "순서를 뒤집음")
        self.set_root_files(GLOB_FILES)
        rc, out = self.granted([SPACE_TOP_RULE, DEEP_RULE] + self.common_rules())
        self.assertGrantOk(rc, out, "글롭과 빈칸")
        # unrendered: 맨 위 글롭의 쓰기 셋과, 글롭 낱말이 든 실행 셋
        self.assertEqual(len(out["unrendered"]), 6, out["unrendered"])
        self.assertSame(self.unrendered_targets(out), GLOB_TOPS + self.file_run_targets(GLOB_FILES))


if __name__ == "__main__":
    unittest.main()
