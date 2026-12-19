"""hb needs --format claude가 글롭이 든 allowed_files의 쓰기 규칙을 내지 않는지 보는 테스트
(execution-handoff-glob 할 일 01, 완료 기준 C1, C2, C3).

상황마다 임시 git 저장소에 할 일 둘짜리 작업 폴더를 만들고, 실제 hb.py를 subprocess로 부른다.
needs는 검사를 돌리지 않으므로 pytest가 깔리지 않은 파이썬에서도 돈다.

이 테스트가 기대는 글자(설명서 "예외 상황"과 할 일 본문 "만들 것의 모양"):
  글롭 글자(*, ?, [, ])가 든 allowed_files   슬래시가 있든 없든 allowed에 어느 꼴(Edit(/…), Edit(./…), Edit(//…))로도 없고
                                             unrendered (who implementer, 이유에 "글롭이 든 쓰기 경로").
                                             근거: Edit(/s*) 규칙 하나로 sub/a.py 쓰기가 허용된 실측
  글롭과 적을 수 없는 글자가 함께 든 경로    unrendered, 이유가 모두 있다
  글롭이 없는 allowed_files                  지금 글자 그대로 (Edit(/<이름>), Edit(./<경로>). 가운데 빈칸 포함)
  진행표, 변경 기록, 실행 항목               지금 글자 그대로
  작업 폴더 안의 글롭 쓰기 (지휘의 것)       지금 글자 그대로 Edit(./<경로>) (tasks/*.md, eval-*.md, review-*.md)
  그 글롭과 닮은 allowed_files               작업 폴더 밖이면(맨 위의 tasks/*.md, 다른 작업 폴더 등) 받아들여지되 unrendered.
                                             이 작업 폴더 안이면 지금처럼 stop이고 목록이 나오지 않는다
  --granted 대조                             글자 그대로. 글롭이 든 allowed_files의 규칙을 주면 넘친다
  중립 목록(entries)                         바뀌지 않는다
하네스 명령과 테스트 명령의 앞머리(파이썬, hb.py, 저장소의 경로)는 돌리는 환경의 것이라, 기대 글자에 그 값을 끼워 넣는다.
실행: <python> -m pytest tests/test_hb_needs_claude_glob.py
"""
import collections
import json
import os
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
TOP = "README.md"
DEEP = "lib/deep_mod_5507.py"
SPACE_TOP = "a b_5507.py"
SPACE_DEEP = "docs/a b_5507.md"
TEST_ARG = "tests/test_deep_5507.py"
TASK_GLOB = {
    "id": "01",
    "title": "글롭",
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
MESSAGE = "fix: 글롭"

ENTRY_KEYS = ("who", "kind", "target", "why")
PLAIN_KEYS = {"verdict", "stage", "entries", "summary"}
SAFE_PUNCT = "_-./:=@%+,"
GLOB_CHARS = "*?[]"
GLOB_REASON = "글롭이 든 쓰기 경로"
GLOB_REASON_HINT = "파일 이름을 그대로 적는다"
OLD_GLOB_REASONS = ("맨 위 경로의 글롭 표기 미확인", "맨 위 경로의 글롭과 빈칸이 함께 든 표기 미확인")

# 할 일 본문 "테스트에서 볼 것"의 글롭 경로 일곱 (슬래시가 없는 것 둘, 있는 것 다섯)
GLOB_PATHS = ["s*", "*.py", "tests/*.py", "data/file?.json", "lib/a[1].py", "src/**/x.py", "app/[id]/page.tsx"]
# 대조에서 쓰는 글롭 경로 셋과, 예전에 그 경로에 나오던 규칙
# 슬래시가 든 경로에 글롭 글자가 닫는 대괄호 하나만 든 것 (GLOB_PATHS의 일곱과 따로 본다)
SLASH_CLOSE_BRACKET = "lib/b]_5507.py"
# 글롭 일곱이 든 할 일(파일 아홉)과 글롭이 없는 할 일(파일 둘)을 --format 없이 불렀을 때의 summary. 지금 글자 그대로다
PLAIN_SUMMARY_GLOBS = "개발 단계 할 일 01의 필요 권한 29건: 쓰기 10, 실행 17, 보조 AI 부르기 2"
PLAIN_SUMMARY_NO_GLOB = "개발 단계 할 일 01의 필요 권한 22건: 쓰기 3, 실행 17, 보조 AI 부르기 2"
GRANT_GLOBS = ["s*", "*.py", "tests/*.py"]
GRANT_GLOB_RULES = ["Edit(/s*)", "Edit(/*.py)", "Edit(./tests/*.py)"]

# --- 고정된 글자로 적은 기대 규칙 ---
TOP_RULE = "Edit(/README.md)"
DEEP_RULE = "Edit(./lib/deep_mod_5507.py)"
SPACE_TOP_RULE = "Edit(/a b_5507.py)"
SPACE_DEEP_RULE = "Edit(./docs/a b_5507.md)"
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
PLAIN_ADD = "Bash(git add README.md lib/deep_mod_5507.py)"
PLAIN_DIFF = "Bash(git diff HEAD -- README.md lib/deep_mod_5507.py)"
PLAIN_COMMIT = "Bash(git commit -m 'fix: 글롭' -- README.md lib/deep_mod_5507.py .harness/artifacts/work/w1)"
# 지휘가 쓰는 작업 폴더 안의 규칙. 글롭이 든 셋도 지금 글자 그대로다
WORK_SPEC_RULE = "Edit(./.harness/artifacts/work/w1/spec.md)"
WORK_TASKS_JSON_RULE = "Edit(./.harness/artifacts/work/w1/tasks.json)"
WORK_TASKS_RULE = "Edit(./.harness/artifacts/work/w1/tasks/*.md)"
WORK_EVAL_RULE = "Edit(./.harness/artifacts/work/w1/eval-*.md)"
WORK_REVIEW_RULE = "Edit(./.harness/artifacts/work/w1/review-*.md)"

# 글롭과 규칙으로 적을 수 없는 글자가 함께 든 경로와, 글롭 이유 말고도 이유에 있어야 하는 글. 모두 "mix_5507"이 든다
MIXED_PATHS = {
    "슬래시가 든 글롭과 괄호": ("lib/mix_5507*(1).py", ["닫는 괄호", "여는 괄호"]),
    "맨 위 글롭과 닫는 괄호": ("mix_5507*).py", ["닫는 괄호"]),
    "맨 위 글롭과 세미콜론": ("*;mix_5507.py", [";"]),
    "슬래시가 든 글롭과 달러": ("src/$mix_5507?.py", ["$"]),
    "글롭과 역슬래시": ("mix_5507\\*.json", ["역슬래시"]),
    "글롭과 !로 시작하는 마디": ("!mix_5507/*.py", ["!로 시작하는 마디"]),
    "대괄호와 파이프": ("app/[id]/mix_5507|x.tsx", ["|"]),
    "글롭과 빈칸으로 시작하는 마디": ("lib/ mix_5507*.py", ["빈칸으로 시작하거나 끝나는 마디"]),
    "글롭과 빈칸으로 끝나는 마디": ("lib /mix_5507?.py", ["빈칸"]),
}

# 지휘의 작업 폴더 글롭(tasks/*.md, eval-*.md, review-*.md)과 닮았지만 할 일의 allowed_files인 경로.
# needs가 받아들이고(작업 폴더 w1의 안이 아니다), 글롭이 든 구현자의 쓰기라 규칙이 나오지 않아야 한다
WORK_LIKE_GLOBS = {
    "맨 위의 tasks/*.md": "tasks/*.md",
    "맨 위의 eval-*.md": "eval-*.md",
    "맨 위의 review-*.md": "review-*.md",
    ".harness의 규칙 문서": ".harness/docs/*.md",
    "다른 작업 폴더": WORK_ROOT + "/w2/tasks/*.md",
    "다른 작업 폴더의 eval-*.md": WORK_ROOT + "/w2/eval-*.md",
    "다른 작업 폴더의 review-*.md": WORK_ROOT + "/w2/review-*.md",
    "글롭이 이 작업 폴더에 맞는 것": WORK_ROOT + "/*/tasks/*.md",
}
# 이 작업 폴더 안을 글자 그대로 가리키는 allowed_files. needs가 목록을 내기 전에 멈춘다 (task_file_fault)
OWN_WORK_GLOBS = [WORK_DIR + "/tasks/*.md", WORK_DIR + "/eval-*.md", WORK_DIR + "/review-*.md"]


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


class NeedsClaudeGlobBase(unittest.TestCase):
    """가짜 저장소와 도우미. 테스트는 아래 묶음들에 있다."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="hb-needs-glob-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.repo = os.path.abspath(self.root)
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.write(".gitignore", "logs/\n__pycache__/\n.pytest_cache/\n")
        self.write("conftest.py", "")
        self.write(TOP, "# 맨 위\n")
        # 글롭 s*가 폴더 이름에 맞는 꼴 (실측에서 Edit(/s*)가 sub/a.py 쓰기를 허용했다)
        self.write("sub/a.py", "A = 1\n")
        self.write(DEEP, "def f():\n    return 1\n")
        self.write(TEST_ARG, "def test_f():\n    assert 1 == 1\n")
        self.write(".harness/docs/checks.json", json.dumps(CHECKS, ensure_ascii=False))
        self.set_tasks(TASK_GLOB, TASK_OTHER)
        self.write(WORK_DIR + "/spec.md", "# 설명서\n\n상태: 확정\n")
        self.write(INDEX, "# 진행표\n\n상태: 확정\n")
        self.write(WORK_DIR + "/tasks/01-glob.md", "# 01 글롭\n")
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

    def set_files(self, files):
        self.set_tasks(dict(TASK_GLOB, allowed_files=list(files)), TASK_OTHER)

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

    def stage(self, stage, *args):
        """단계 하나의 --format claude 출력 (ok여야 한다)."""
        rc, out = self.hb("needs", "--work", WORK, "--stage", stage, *args, "--format", "claude")
        self.assertEqual((rc, out.get("verdict")), (0, "ok"), out)
        self.assertShape(out)
        return out

    def task(self, *args):
        """할 일 01의 --format claude 출력 (ok여야 한다). 커밋 메시지는 MESSAGE."""
        return self.stage("dev", "--task", "01", *(args or ("--commit-message", MESSAGE)))

    def plain(self, *args):
        """할 일 01의 --format 없는 출력 (ok여야 한다)."""
        rc, out = self.hb("needs", "--work", WORK, "--stage", "dev", "--task", "01", *args)
        self.assertEqual((rc, out.get("verdict")), (0, "ok"), out)
        self.assertTrue(out.get("entries"), out)
        return out

    def granted(self, rules):
        """받은 규칙들과 대조한 결과 (종료 코드, 출력). --granted는 맨 뒤에 준다."""
        return self.hb("needs", "--work", WORK, "--stage", "dev", "--task", "01", "--commit-message", MESSAGE,
                       "--format", "claude", "--granted", *rules)

    # --- 확인 ---
    def assertSame(self, got, want, note=None):
        """두 목록이 순서만 빼고 꼭 같다(같은 것이 두 번 나오면 두 번으로 센다)."""
        got_count = collections.Counter(json.dumps(x, ensure_ascii=False) for x in got)
        want_count = collections.Counter(json.dumps(x, ensure_ascii=False) for x in want)
        self.assertEqual({"빠진 것": sorted((want_count - got_count).elements()),
                          "넘친 것": sorted((got_count - want_count).elements())},
                         {"빠진 것": [], "넘친 것": []}, note)

    def assertShape(self, out):
        """세 칸이 목록이고, allowed에 겹침이 없고, unrendered의 항목은 중립 목록에 있는 것 그대로에 이유가 붙은 것이다."""
        for key in ("entries", "tools", "allowed", "unrendered"):
            self.assertIsInstance(out.get(key), list, (key, out))
        self.assertEqual(len(out["allowed"]), len(set(out["allowed"])), sorted(out["allowed"]))
        entry_count = collections.Counter(json.dumps(four(e), ensure_ascii=False) for e in out["entries"])
        left = collections.Counter()
        for item in out["unrendered"]:
            self.assertIsInstance(item.get("reason"), str, item)
            self.assertTrue(item["reason"].strip(), item)
            left[json.dumps(four(item), ensure_ascii=False)] += 1
        self.assertEqual(sorted((left - entry_count).elements()), [], "목록에 없는 항목이 unrendered에 있음")

    def assertGlobWrite(self, out, path, note=None):
        """글롭 경로 path의 쓰기 항목이 unrendered에 꼭 하나 있고(구현자, 이유에 글롭), allowed에는 어느 꼴로도 없다.
        그 항목을 돌려준다."""
        found = [u for u in out["unrendered"] if u["kind"] == "write" and u["target"] == path]
        self.assertEqual(len(found), 1, (note, path, out["unrendered"]))
        self.assertEqual(found[0]["who"], "implementer", (note, found[0]))
        self.assertIn(GLOB_REASON, found[0]["reason"], (note, found[0]))
        self.assertIn(GLOB_REASON_HINT, found[0]["reason"], (note, found[0]))
        for old in OLD_GLOB_REASONS:
            self.assertNotIn(old, found[0]["reason"], (note, found[0]))
        for form in ("Edit(/%s)", "Edit(./%s)", "Edit(//%s)"):
            self.assertNotIn(form % path, out["allowed"], (note, path))
        self.assertEqual([r for r in self.edit_rules(out) if path in r], [], (note, path))
        return found[0]

    def assertGrantStop(self, rc, out, missing, extra, note=None):
        """멈추고(종료 값 0 아님), 빠진 규칙과 넘친 규칙이 꼭 맞게 나온다. 쓸 수 있는 목록은 내지 않는다."""
        self.assertNotEqual(rc, 0, (note, out))
        self.assertEqual(out.get("verdict"), "stop", (note, out))
        self.assertNotIn("entries", out, (note, out))
        for key in ("missing", "extra"):
            self.assertIsInstance(out.get(key), list, (note, key, out))
        self.assertEqual({"missing": sorted(out["missing"]), "extra": sorted(out["extra"])},
                         {"missing": sorted(missing), "extra": sorted(extra)}, note)

    def unrendered_targets(self, out, kind=None):
        return [u["target"] for u in out["unrendered"] if kind is None or u["kind"] == kind]

    def edit_rules(self, out):
        return [r for r in out["allowed"] if r.startswith("Edit(")]

    def glob_edit_rules(self, out):
        """allowed의 Edit 규칙 가운데 글롭 글자가 든 것들."""
        return [r for r in self.edit_rules(out) if any(c in r for c in GLOB_CHARS)]

    # --- 기대 글자 ---
    def env_words(self):
        texts = [rule_word(w) for w in (sys.executable, HB_ABS, self.repo)]
        self.assertNotIn(None, texts, "테스트를 돌리는 환경의 경로에 규칙으로 적을 수 없는 글자가 있음")
        return texts

    def hb_rule(self, tail):
        python, program, repo = self.env_words()
        return "Bash(%s %s --repo %s %s)" % (python, program, repo, tail)

    def pytest_rule(self):
        return "Bash(%s -m pytest %s)" % (self.env_words()[0], TEST_ARG)

    def task_hb_rules(self):
        return [self.hb_rule(t) for t in (
            "preflight --work w1 --task 01", "check --work w1 --task 01 --phase red",
            "check --work w1 --task 01 --phase green", "done --work w1 --task 01",
            "setup-fix --work w1 --task 01 --phase before", "setup-fix --work w1 --task 01 --phase after")]

    def common_rules(self):
        """할 일 01에서 파일 낱말이 들지 않은 규칙 17개: 진행표, 테스트 명령, 하네스 명령 여섯, git 읽기, 검토 앞뒤, 작업 폴더 올리기."""
        return ([INDEX_RULE, self.pytest_rule()] + self.task_hb_rules()
                + GIT_READ_RULES + REVIEW_GUARD_RULES + [ADD_WORK_RULE])

    def file_run_targets(self, files):
        """할 일 01에서 파일 낱말이 든 실행 항목 셋의 대상: 올리기, 변경 기록 뜨기, 커밋."""
        return [
            ["git", "add", *files],
            ["git", "diff", "HEAD", "--", *files, ">", WORK_DIR + "/logs/01-impl-diff.log"],
            ["git", "commit", "-m", MESSAGE, "--", *files, WORK_DIR],
        ]


class GlobWriteUnrenderedCase(NeedsClaudeGlobBase):
    """C1: 글롭이 든 allowed_files의 쓰기는 슬래시가 있든 없든 규칙이 아니라 unrendered다."""

    def test_c1_each_glob_path_has_no_rule_in_any_form_and_is_unrendered_with_the_glob_reason(self):
        self.assertEqual(len(GLOB_PATHS), 7)
        for path in GLOB_PATHS:
            self.set_files([TOP, path, DEEP])
            out = self.task()
            item = self.assertGlobWrite(out, path, path)
            self.assertEqual(item["reason"].count(GLOB_REASON), 1, (path, item))
            self.assertEqual(self.unrendered_targets(out, "write"), [path], path)
            # 글롭 글자가 든 Edit 규칙은 하나도 없다. Edit 규칙은 꼭 셋: 맨 위 파일, 깊은 파일, 진행표
            self.assertEqual(self.glob_edit_rules(out), [], path)
            self.assertSame(self.edit_rules(out), [TOP_RULE, DEEP_RULE, INDEX_RULE], path)

    def test_c1_all_glob_paths_in_one_task_are_all_unrendered_and_no_edit_rule_has_a_glob_character(self):
        files = [TOP] + GLOB_PATHS + [DEEP]
        self.set_files(files)
        out = self.task()
        for path in GLOB_PATHS:
            self.assertGlobWrite(out, path, path)
        self.assertSame(self.unrendered_targets(out, "write"), GLOB_PATHS)
        self.assertEqual(self.glob_edit_rules(out), [])
        self.assertSame(self.edit_rules(out), [TOP_RULE, DEEP_RULE, INDEX_RULE])
        # 할 일에 없는 아래 폴더의 파일(sub/a.py)을 여는 규칙이 없다
        self.assertEqual([r for r in self.edit_rules(out) if "sub" in r], [])
        # 글롭이 든 allowed_files의 올리기, 변경 기록 뜨기, 커밋은 지금처럼 unrendered다
        self.assertSame(self.unrendered_targets(out), GLOB_PATHS + self.file_run_targets(files))
        self.assertSame(out["allowed"], [TOP_RULE, DEEP_RULE] + self.common_rules())

    def test_c1_top_glob_names_that_were_unrendered_before_now_carry_the_one_glob_reason(self):
        # 슬래시가 없는 ?, [, ], **, 그리고 *와 빈칸이 함께 든 이름: unrendered 그대로, 이유는 "글롭이 든 쓰기 경로" 하나
        cases = {
            "물음표": "file?_5507.json",
            "대괄호": "a[1]_5507.py",
            "닫는 대괄호만": "b]_5507.py",
            "별표 둘": "**_5507.md",
            "별표와 물음표": "*?_5507.py",
            "별표와 빈칸": "a *_5507.py",
        }
        for label, path in cases.items():
            self.assertNotIn("/", path, label)
            self.set_files([TOP, path, DEEP])
            out = self.task()
            item = self.assertGlobWrite(out, path, label)
            self.assertEqual(item["reason"].count(GLOB_REASON), 1, (label, item))
            self.assertNotIn("미확인", item["reason"], (label, item))
            self.assertEqual(self.unrendered_targets(out, "write"), [path], label)
            self.assertSame(self.edit_rules(out), [TOP_RULE, DEEP_RULE, INDEX_RULE], label)

    def test_c1_slash_path_whose_only_glob_character_is_a_close_bracket_is_unrendered_and_has_no_edit_rule(self):
        path = SLASH_CLOSE_BRACKET
        self.assertIn("/", path)
        self.assertEqual([c for c in path if c in GLOB_CHARS], ["]"])
        self.assertNotIn(path, GLOB_PATHS)
        self.set_files([TOP, path, DEEP])
        out = self.task()
        item = self.assertGlobWrite(out, path)
        self.assertEqual(item["reason"].count(GLOB_REASON), 1, item)
        self.assertNotIn("미확인", item["reason"], item)
        self.assertEqual(self.unrendered_targets(out, "write"), [path])
        # 어느 꼴의 Edit 규칙에도 그 이름이 없고, 글롭 글자가 든 Edit 규칙이 없다
        self.assertEqual([r for r in self.edit_rules(out) if "b]_5507" in r], [])
        self.assertEqual(self.glob_edit_rules(out), [])
        # 같은 할 일의 글롭 없는 파일 둘과 진행표의 규칙은 그대로 하나씩 있다
        for rule in (TOP_RULE, DEEP_RULE, INDEX_RULE):
            self.assertEqual(out["allowed"].count(rule), 1, rule)
        self.assertSame(self.edit_rules(out), [TOP_RULE, DEEP_RULE, INDEX_RULE])
        self.assertSame(out["allowed"], [TOP_RULE, DEEP_RULE] + self.common_rules())

    def test_c1_path_with_a_glob_and_characters_not_writable_in_a_rule_has_every_reason(self):
        for label, (path, reasons) in MIXED_PATHS.items():
            self.assertIn("mix_5507", path, label)
            self.assertTrue(any(c in path for c in GLOB_CHARS), label)
            self.set_files([TOP, path, DEEP])
            out = self.task()
            item = self.assertGlobWrite(out, path, label)
            for text in reasons:
                self.assertIn(text, item["reason"], (label, item))
            self.assertEqual(self.unrendered_targets(out, "write"), [path], label)
            self.assertEqual([r for r in self.edit_rules(out) if "mix_5507" in r], [], label)
            self.assertSame(self.edit_rules(out), [TOP_RULE, DEEP_RULE, INDEX_RULE], label)

    def needs_verdict(self, files):
        """allowed_files를 files로 두고 할 일 01의 --format claude를 부른 (종료 값이 0인지, 판정, 출력)."""
        self.set_files(files)
        rc, out = self.hb("needs", "--work", WORK, "--stage", "dev", "--task", "01",
                          "--commit-message", MESSAGE, "--format", "claude")
        return rc == 0, out.get("verdict"), out

    def test_c1_a_glob_allowed_file_that_looks_like_a_work_folder_glob_gets_no_edit_rule(self):
        # 이 작업 폴더 안을 가리키는 allowed_files는 지금처럼 목록을 내기 전에 멈춘다 (규칙이 새로 나오지 않는다)
        for path in OWN_WORK_GLOBS:
            ok, verdict, out = self.needs_verdict([TOP, path, DEEP])
            self.assertEqual((ok, verdict), (False, "stop"), (path, out))
            for key in ("allowed", "entries", "unrendered"):
                self.assertNotIn(key, out, (path, out))
            self.assertIn("작업 폴더 안을 가리킴", out.get("reason", ""), (path, out))
        # 닮았지만 작업 폴더 밖인 경로는 받아들여진다
        verdicts = {label: self.needs_verdict([TOP, path, DEEP])[:2] for label, path in WORK_LIKE_GLOBS.items()}
        self.assertEqual(verdicts, {label: (True, "ok") for label in WORK_LIKE_GLOBS})
        # 그리고 구현자의 글롭 쓰기라 어느 꼴의 Edit 규칙도 없다. 진행표의 규칙은 그대로 나온다
        for label, path in WORK_LIKE_GLOBS.items():
            self.set_files([TOP, path, DEEP])
            out = self.task()
            item = self.assertGlobWrite(out, path, label)
            self.assertEqual(item["reason"].count(GLOB_REASON), 1, (label, item))
            self.assertEqual(self.unrendered_targets(out, "write"), [path], label)
            self.assertEqual(self.glob_edit_rules(out), [], label)
            self.assertEqual(out["allowed"].count(INDEX_RULE), 1, label)
            self.assertSame(self.edit_rules(out), [TOP_RULE, DEEP_RULE, INDEX_RULE], label)

    def test_c1_all_work_folder_like_globs_in_one_task_are_unrendered_and_only_the_index_rule_is_in_the_work_folder(self):
        paths = list(WORK_LIKE_GLOBS.values())
        files = [TOP] + paths + [DEEP]
        self.set_files(files)
        out = self.task()
        for path in paths:
            self.assertGlobWrite(out, path, path)
        self.assertSame(self.unrendered_targets(out, "write"), paths)
        self.assertEqual(self.glob_edit_rules(out), [])
        # .harness 아래를 여는 Edit 규칙은 진행표 하나뿐이다
        self.assertEqual([r for r in self.edit_rules(out) if ".harness" in r], [INDEX_RULE])
        self.assertEqual([r for r in self.edit_rules(out) if any(w in r for w in ("tasks/", "eval-", "review-"))], [])
        self.assertSame(self.unrendered_targets(out), paths + self.file_run_targets(files))
        self.assertSame(out["allowed"], [TOP_RULE, DEEP_RULE] + self.common_rules())


class GlobUnchangedRulesCase(NeedsClaudeGlobBase):
    """C2: 글롭이 없는 파일, 진행표, 변경 기록, 실행 항목, 작업 폴더 안의 글롭 규칙, 중립 목록은 지금 글자 그대로다."""

    def test_c2_files_without_globs_index_test_and_harness_commands_keep_their_rules_beside_glob_files(self):
        files = [TOP, "s*", SPACE_TOP, "tests/*.py", DEEP, SPACE_DEEP]
        self.set_files(files)
        out = self.task()
        want = [TOP_RULE, SPACE_TOP_RULE, DEEP_RULE, SPACE_DEEP_RULE] + self.common_rules()
        self.assertEqual(len(want), 21)
        self.assertSame(out["allowed"], want)
        for rule in (TOP_RULE, SPACE_TOP_RULE, DEEP_RULE, SPACE_DEEP_RULE, INDEX_RULE, self.pytest_rule(),
                     *self.task_hb_rules()):
            self.assertEqual(out["allowed"].count(rule), 1, rule)
        # 글롭이 든 파일만 unrendered다 (쓰기 둘). 파일 낱말이 든 명령 셋은 지금처럼 unrendered다
        self.assertSame(self.unrendered_targets(out, "write"), ["s*", "tests/*.py"])
        self.assertSame(self.unrendered_targets(out), ["s*", "tests/*.py"] + self.file_run_targets(files))
        for path in ("s*", "tests/*.py"):
            self.assertGlobWrite(out, path)

    def test_c2_task_without_any_glob_has_exactly_the_rules_it_has_now(self):
        out = self.task()
        want = [TOP_RULE, DEEP_RULE, LOG_RULE, PLAIN_ADD, PLAIN_DIFF, PLAIN_COMMIT] + self.common_rules()
        self.assertEqual(len(want), 23)
        self.assertSame(out["allowed"], want)
        self.assertEqual(out["unrendered"], [])
        # 가운데 빈칸이 든 이름도 지금 글자 그대로 규칙이다
        self.set_files([SPACE_TOP, SPACE_DEEP])
        out = self.task()
        self.assertEqual(out["unrendered"], [])
        self.assertSame(self.edit_rules(out), [SPACE_TOP_RULE, SPACE_DEEP_RULE, INDEX_RULE, LOG_RULE])

    def test_c2_work_folder_glob_rules_of_plan_eval_and_review_stay_dot_slash_rules(self):
        # 하네스가 스스로 내는 작업 폴더 안의 글롭 쓰기 규칙 셋은 그대로다 (할 일에 글롭이 있어도)
        self.set_files([TOP, "s*", "tests/*.py"])
        plan = self.stage("plan")
        self.assertSame(self.edit_rules(plan), [WORK_SPEC_RULE, INDEX_RULE, WORK_TASKS_JSON_RULE, WORK_TASKS_RULE])
        self.assertSame(plan["allowed"], [
            WORK_SPEC_RULE, INDEX_RULE, WORK_TASKS_JSON_RULE, WORK_TASKS_RULE,
            ADD_WORK_RULE, self.hb_rule("preflight --work w1"),
        ])
        evaluation = self.stage("eval")
        self.assertSame(evaluation["allowed"], [
            WORK_EVAL_RULE, INDEX_RULE, WORK_TASKS_JSON_RULE, WORK_TASKS_RULE,
            "Bash(git status --porcelain)", "Bash(git rev-parse HEAD)", ADD_WORK_RULE,
            self.hb_rule("changes --work w1"),  # 변경 비교는 값도 닫는 괄호도 없는 changes 명령이라 규칙 하나가 된다
        ])
        review = self.stage("review")
        self.assertSame(review["allowed"], [
            WORK_REVIEW_RULE, INDEX_RULE, WORK_TASKS_JSON_RULE, WORK_TASKS_RULE,
            "Bash(git rev-parse HEAD)", "Bash(git status --porcelain)", ADD_WORK_RULE,
            self.hb_rule("review --work w1"),  # 검수 명령에는 --since도 값의 자리도 없어 규칙 하나가 된다
        ])
        for label, out in (("plan", plan), ("eval", evaluation), ("review", review)):
            self.assertEqual(self.unrendered_targets(out, "write"), [], label)  # 쓰기는 모두 규칙이다
            for item in out["unrendered"]:
                self.assertNotIn(GLOB_REASON, item["reason"], (label, item))
        self.assertEqual(self.glob_edit_rules(plan), [WORK_TASKS_RULE])
        self.assertSame(self.glob_edit_rules(evaluation), [WORK_EVAL_RULE, WORK_TASKS_RULE])
        self.assertSame(self.glob_edit_rules(review), [WORK_REVIEW_RULE, WORK_TASKS_RULE])

    def test_c2_neutral_list_is_the_same_with_and_without_format_claude(self):
        cases = (
            ("글롭 일곱", [TOP] + GLOB_PATHS + [DEEP], ("--commit-message", MESSAGE), PLAIN_SUMMARY_GLOBS),
            ("글롭 일곱, 커밋 메시지 없음", [TOP] + GLOB_PATHS + [DEEP], (), PLAIN_SUMMARY_GLOBS),
            ("글롭 없음", [TOP, DEEP], ("--commit-message", MESSAGE), PLAIN_SUMMARY_NO_GLOB),
        )
        for label, files, args, summary in cases:
            self.set_files(files)
            plain = self.plain(*args)
            self.assertEqual(set(plain), PLAIN_KEYS, label)  # --format을 주지 않으면 더해지는 칸이 없다
            self.assertEqual(plain["summary"], summary, label)  # 글롭이 든 할 일의 summary도 지금 글자 그대로다
            out = self.task(*args) if args else self.stage("dev", "--task", "01")
            self.assertEqual(out["entries"], plain["entries"], label)
            self.assertEqual(self.plain(*args), plain, label)  # 부른 뒤에도 출력이 그대로다
            # 글롭이 든 파일도 중립 목록에는 적힌 글자 그대로 쓰기 항목으로 있다
            writes = [e for e in plain["entries"] if e["kind"] == "write"]
            self.assertEqual([e["target"] for e in writes], list(files) + [INDEX], label)
            self.assertEqual([e["who"] for e in writes], ["implementer"] * len(files) + ["conductor"], label)
            self.assertIn(["git", "add", *files], [e["target"] for e in plain["entries"]], label)


class GlobGrantedCase(NeedsClaudeGlobBase):
    """C3: 글롭이 든 allowed_files의 규칙을 --granted에 주면 넘친다. 꼭 맞게 주면 unrendered가 남아 있어도 ok다."""

    FILES = [TOP] + GRANT_GLOBS + [DEEP]

    def exact(self):
        return [TOP_RULE, DEEP_RULE] + self.common_rules()

    def test_c3_granting_a_glob_write_rule_on_top_of_the_exact_rules_stops_with_that_rule_in_extra(self):
        self.set_files(self.FILES)
        exact = self.exact()
        for rule in GRANT_GLOB_RULES:
            rc, out = self.granted(exact + [rule])
            self.assertGrantStop(rc, out, [], [rule], rule)
            self.assertEqual(out["extra"], [rule])
        rc, out = self.granted(exact + GRANT_GLOB_RULES)
        self.assertGrantStop(rc, out, [], GRANT_GLOB_RULES, "셋 모두")
        # 다른 꼴로 줘도 넘친다
        for rule in ("Edit(./s*)", "Edit(//s*)", "Edit(./*.py)", "Edit(/tests/*.py)"):
            rc, out = self.granted(exact + [rule])
            self.assertGrantStop(rc, out, [], [rule], rule)

    def test_c3_granting_exactly_the_allowed_rules_is_ok_and_the_glob_writes_stay_unrendered(self):
        self.set_files(self.FILES)
        exact = self.exact()
        self.assertEqual(len(exact), 19)
        rc, out = self.granted(exact)
        self.assertEqual((rc, out.get("verdict")), (0, "ok"), out)
        self.assertEqual((out.get("missing"), out.get("extra")), ([], []), out)
        self.assertShape(out)
        self.assertSame(out["allowed"], exact)
        for path in GRANT_GLOBS:
            self.assertGlobWrite(out, path, path)
        self.assertSame(self.unrendered_targets(out, "write"), GRANT_GLOBS)
        self.assertSame(self.unrendered_targets(out), GRANT_GLOBS + self.file_run_targets(self.FILES))
        rc, out = self.granted(list(reversed(exact)))
        self.assertEqual((rc, out.get("verdict")), (0, "ok"), out)
        # allowed에서 받은 규칙을 그대로 돌려주면 ok다 (글롭 규칙은 그 안에 없다)
        allowed = self.task()["allowed"]
        self.assertEqual([r for r in allowed if r in GRANT_GLOB_RULES], [])
        rc, out = self.granted(allowed)
        self.assertEqual((rc, out.get("verdict")), (0, "ok"), out)


if __name__ == "__main__":
    unittest.main()
