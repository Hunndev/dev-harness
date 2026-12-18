"""hb needs 명령의 테스트: 개발 단계의 할 일별·역할별 목록(--stage dev --task)과 검사 계약의 부가 검사 항목(aux).

상황마다 임시 git 저장소에 할 일 둘짜리 작업 폴더를 만들고, 실제 hb.py를 subprocess로 부른다.
needs는 검사를 돌리지 않으므로 pytest가 깔리지 않은 파이썬에서도 돈다.
--format claude와 --granted(할 일 03)는 여기서 보지 않는다.

이 테스트가 기대는 글자(앞 할 일에서 정해진 것과 지휘가 정한 것):
  항목의 칸      who, kind, target, why. 커밋 메시지를 받지 못한 커밋 항목에만 missing: "commit-message"
  하네스 명령    [<needs를 돌린 파이썬>, <hb.py의 절대 경로>, "--repo", <저장소>, <명령>, "--work", <작업>, ...]
  할 일의 테스트 pytest면 [<needs를 돌린 파이썬>, "-m", "pytest", *check_args], 아니면 계약의 command 뒤에 check_args.
                 runner로 가른다. pytest 계약에 command가 함께 있어도 pytest 쪽이다
  읽기용 git 셋  ["git", "status"], ["git", "log", "-1", "--oneline"], ["git", "diff", "--cached", "--name-only"]
  검토 앞뒤 셋   ["git", "diff", "HEAD", "|", "shasum"], ["git", "status", "--porcelain"],
                 ["git", "ls-files", "-o", "--exclude-standard", "-z", "|", "xargs", "-0", "shasum", "|", "shasum"]
  올리기 둘      ["git", "add", *allowed_files], ["git", "add", <작업 폴더>]
  커밋           ["git", "commit", "-m", <글 또는 "<커밋 메시지>">, "--", *allowed_files, <작업 폴더>]
                 --commit-message ""(빈 글)는 받지 못한 것과 같다: 글 자리에 "<커밋 메시지>", missing: "commit-message"
  변경 기록      ["git", "diff", "HEAD", "--", *allowed_files, ">", <작업 폴더>/logs/<번호>-impl-diff.log] (실행 항목)
  보조 AI        지휘의 kind "agent" 항목 둘. 대상은 "hb:implementer"와 "hb:reviewer"
  멈춤           verdict "stop"과 reason. entries 칸이 없다. aux의 모양이 틀려 멈추면 reason에 "aux"라는 글자가 있다
실행: <python> -m pytest tests/test_hb_needs_dev.py -rA
"""
import collections
import json
import os
import posixpath
import shutil
import subprocess
import sys
import tempfile
import textwrap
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
# 두 할 일은 파일도 테스트 인자도 겹치지 않는다. 이름은 경로나 다른 낱말에 우연히 들지 않게 지었다.
TASK_A = {
    "id": "01",
    "title": "알파",
    "kind": "feature",
    "criteria": ["C1"],
    "allowed_files": ["alpha_mod_7731.py", "tests/test_alpha_7731.py"],
    "check_args": ["tests/test_alpha_7731.py"],
}
TASK_B = {
    "id": "02",
    "title": "베타",
    "kind": "bug",
    "criteria": ["C2"],
    "allowed_files": ["lib/beta_mod_9942.py", "tests/test_beta_9942.py", "data/beta_9942.json"],
    "check_args": ["tests/test_beta_9942.py", "-k", "trim_9942"],
}
# 그 할 일의 것임을 알아보는 글자: 파일 이름, 테스트 인자, 변경 기록의 이름
MARKS = {
    "01": ["alpha_mod_7731.py", "tests/test_alpha_7731.py", "01-impl-diff"],
    "02": ["lib/beta_mod_9942.py", "tests/test_beta_9942.py", "data/beta_9942.json", "trim_9942", "02-impl-diff"],
}
MESSAGE = "feat: 알파 기능"
MESSAGE_SLOT = "<커밋 메시지>"
JEST_COMMAND = "run-product-tests-4417"
VALID_AUX = [["lint-tool-5521", ".", "--max-line-length=88"], ["type-check-8834", "--config", "conf dir/x.toml"]]
# 모양이 틀린 aux.
# aux 전체가 목록이 아닌 것: 원소를 하나씩 돌 수 있는 것(문자열, 사전), 돌 수 없는 것(숫자), 돌아도 원소가 없는 것(빈 사전, 빈 문자열).
# aux가 목록인지 보지 않고 원소만 검사하면 숫자에서는 죽고 빈 것은 "없음"으로 받아들인다.
# 목록인 것은 앞의 명령 하나가 맞는 것이라, 멈춘다면 뒤의 틀린 것 때문이다
BAD_AUX = {
    "목록이 아님 (문자열)": "lint-all-5521 .",
    "목록이 아님 (사전)": {"lint": ["lint-all-5521", "."]},
    "목록이 아님 (숫자)": 88,
    "목록이 아님 (빈 사전)": {},
    "목록이 아님 (빈 문자열)": "",
    "명령이 목록이 아님": [["fmt-ok-1"], "lint-all-5521 ."],
    "빈 명령": [["fmt-ok-1"], []],
    "낱말이 문자열이 아님": [["fmt-ok-1"], ["lint-all-5521", 88]],
    "빈 낱말": [["fmt-ok-1"], ["lint-all-5521", ""]],
}
# 같은 갈래의 틀린 aux 두 개씩. 명령 수, 명령의 길이, 틀린 값은 같고 틀린 자리만 다르다
# (앞의 것은 첫째 명령이, 뒤의 것은 둘째 명령이 틀렸다). 명령 수나 갈래만 적는 이유는 두 계약에서 같아진다
BAD_AUX_PAIRS = {
    "명령이 목록이 아님": (
        ["lint-all-5521 .", ["types-all-8834", "."]],
        [["lint-all-5521", "."], "types-all-8834 ."]),
    "낱말이 문자열이 아님": (
        [["lint-all-5521", 88], ["types-all-8834", "--strict"]],
        [["lint-all-5521", "--strict"], ["types-all-8834", 88]]),
    "빈 낱말": (
        [["lint-all-5521", ""], ["types-all-8834", "--strict"]],
        [["lint-all-5521", "--strict"], ["types-all-8834", ""]]),
}

WHO = ("conductor", "implementer", "reviewer")
KINDS = ("write", "run", "agent", "skill")
ENTRY_KEYS = ("who", "kind", "target", "why")
STAGES = ("plan", "dev", "eval", "review")
FORBIDDEN_WORDS = ("push", "merge", "pull", "rebase", "cherry-pick")
BAD_WORK_NAMES = ("../../..", "../..", "..", ".", "", "a/b", "a\\b", "*", "w?", "[x]")
BAD_WORK_NAME_REASON = "작업 이름이 폴더 이름 하나가 아님"
REVIEW_GUARDS = [
    ["git", "diff", "HEAD", "|", "shasum"],
    ["git", "status", "--porcelain"],
    ["git", "ls-files", "-o", "--exclude-standard", "-z", "|", "xargs", "-0", "shasum", "|", "shasum"],
]
GIT_READS = [["git", "status"], ["git", "log", "-1", "--oneline"], ["git", "diff", "--cached", "--name-only"]]


def inside(path, folder):
    """path가 저장소 기준 상대 경로이고 folder 자신이거나 그 아래인가."""
    if not isinstance(path, str) or not path or os.path.isabs(path):
        return False
    norm = posixpath.normpath(path)
    return norm == folder or norm.startswith(folder + "/")


def words(entry):
    """항목의 대상을 낱말 목록으로. 쓰기와 보조 AI 부르기는 대상 글자 하나다."""
    target = entry["target"]
    return [target] if isinstance(target, str) else list(target)


def mentioning(entries, text):
    """대상의 어느 낱말에든 text가 든 항목들."""
    return [e for e in entries if any(isinstance(w, str) and text in w for w in words(e))]


def triples(entries):
    return [[e["who"], e["kind"], e["target"]] for e in entries]


def is_hb_call(target):
    return any(os.path.basename(w) == os.path.basename(HB_ABS) for w in target)


def changed_task(task, **changes):
    return dict(task, **changes)


class NeedsDevCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="hb-needs-dev-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.repo = os.path.abspath(self.root)
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.write(".gitignore", "logs/\n__pycache__/\n.pytest_cache/\n")
        self.write("conftest.py", "")
        self.write("alpha_mod_7731.py", "def add(a, b):\n    return a + b\n")
        self.write("tests/test_alpha_7731.py", "def test_add():\n    assert 1 + 2 == 3\n")
        self.write("lib/beta_mod_9942.py", "def trim(s):\n    return s.strip()\n")
        self.write("tests/test_beta_9942.py", "def test_trim_9942():\n    assert ' a '.strip() == 'a'\n")
        self.write("data/beta_9942.json", "{}\n")
        self.set_contract()
        self.set_tasks(TASK_A, TASK_B)
        self.write(WORK_DIR + "/spec.md", "# 설명서\n\n상태: 확정\n")
        self.write(INDEX, "# 진행표\n\n상태: 확정\n")
        self.write(WORK_DIR + "/tasks/01-alpha.md", "# 01 알파\n")
        self.write(WORK_DIR + "/tasks/02-beta.md", "# 02 베타\n")
        self.commit("start")

    # --- 도우미 ---
    def git(self, *args):
        r = subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(textwrap.dedent(text))

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)

    def set_contract(self, base=CHECKS, **extra):
        self.write(".harness/docs/checks.json", json.dumps(dict(base, **extra), ensure_ascii=False))

    def set_tasks(self, *tasks, work_dir=WORK_DIR):
        self.write(work_dir + "/tasks.json", json.dumps({"work": WORK, "tasks": list(tasks)}, ensure_ascii=False))

    def use_jest_contract(self):
        self.set_contract(base={
            "version": 1, "runner": "jest", "command": [JEST_COMMAND, "--ci"], "full_args": [],
            "timeout_seconds": 60, "test_globs": ["*.test.txt"]})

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

    def assertEntryShape(self, entry):
        self.assertIsInstance(entry, dict, entry)
        for key in ENTRY_KEYS:
            self.assertIn(key, entry, entry)
        self.assertIn(entry["who"], WHO, entry)
        self.assertIn(entry["kind"], KINDS, entry)
        target = entry["target"]
        if entry["kind"] == "run":
            self.assertIsInstance(target, list, entry)
            self.assertTrue(target, entry)
            for word in target:
                self.assertIsInstance(word, str, entry)
                self.assertTrue(word, entry)
        else:
            self.assertIsInstance(target, str, entry)
            self.assertTrue(target.strip(), entry)
        if entry["kind"] == "write":
            self.assertFalse(target.startswith("./"), entry)
            self.assertFalse(os.path.isabs(target), entry)
        self.assertIsInstance(entry["why"], str, entry)
        self.assertTrue(entry["why"].strip(), entry)
        self.assertNotIn("\n", entry["why"].strip(), entry)

    def entries(self, stage, *args, work=WORK):
        """ok로 낸 목록. 출력과 항목의 모양까지 확인해서 돌려준다."""
        rc, out = self.needs(stage, *args, work=work)
        self.assertEqual((rc, out.get("verdict")), (0, "ok"), out)
        self.assertEqual(out.get("stage"), stage, out)
        self.assertIsInstance(out.get("summary"), str, out)
        self.assertTrue(out["summary"].strip(), out)
        self.assertIsInstance(out.get("entries"), list, out)
        self.assertTrue(out["entries"], out)
        for entry in out["entries"]:
            self.assertEntryShape(entry)
        return out["entries"]

    def dev(self, task_id, *args):
        """할 일 하나의 목록."""
        return self.entries("dev", "--task", task_id, *args)

    def assertStop(self, rc, out):
        self.assertNotEqual(rc, 0, out)
        self.assertEqual(out.get("verdict"), "stop", out)
        self.assertIsInstance(out.get("reason"), str, out)
        self.assertTrue(out["reason"].strip(), out)
        self.assertNotIn("entries", out, out)  # 멈출 때는 쓸 수 있는 목록을 내지 않는다 (빈 목록도 내지 않는다)

    def assertSame(self, got, want, note=None):
        """두 목록이 순서만 빼고 꼭 같다(같은 것이 두 번 나오면 두 번으로 센다). 빠진 것과 넘친 것을 따로 보여 준다."""
        got_count = collections.Counter(json.dumps(x, ensure_ascii=False) for x in got)
        want_count = collections.Counter(json.dumps(x, ensure_ascii=False) for x in want)
        self.assertEqual({"빠진 것": sorted((want_count - got_count).elements()),
                          "넘친 것": sorted((got_count - want_count).elements())},
                         {"빠진 것": [], "넘친 것": []}, note)

    def hb_words(self, name, *rest, work=WORK):
        """하네스 명령의 낱말 전체."""
        return [sys.executable, HB_ABS, "--repo", self.repo, name, "--work", work, *rest]

    def task_pytest_words(self, task):
        """실행기가 pytest일 때 그 할 일의 테스트만 도는 명령."""
        return [sys.executable, "-m", "pytest", *task["check_args"]]

    def diff_log_command(self, task):
        return ["git", "diff", "HEAD", "--", *task["allowed_files"], ">",
                "%s/logs/%s-impl-diff.log" % (WORK_DIR, task["id"])]

    def commit_command(self, task, message):
        return ["git", "commit", "-m", message, "--", *task["allowed_files"], WORK_DIR]

    def want_harness(self, task):
        tid = task["id"]
        return [
            self.hb_words("preflight", "--task", tid),
            self.hb_words("check", "--task", tid, "--phase", "red"),
            self.hb_words("check", "--task", tid, "--phase", "green"),
            self.hb_words("done", "--task", tid),
            self.hb_words("setup-fix", "--task", tid, "--phase", "before"),
            self.hb_words("setup-fix", "--task", tid, "--phase", "after"),
        ]

    def want_git(self, task, message=None):
        return GIT_READS + REVIEW_GUARDS + [
            self.diff_log_command(task),
            ["git", "add", *task["allowed_files"]],
            ["git", "add", WORK_DIR],
            self.commit_command(task, MESSAGE_SLOT if message is None else message),
        ]

    def want(self, task, message=None, aux=(), test_command=None):
        """할 일 하나의 목록 전체: [누가, 종류, 대상]. 이것과 꼭 맞아야 한다."""
        runs = self.want_harness(task) + self.want_git(task, message) + [list(c) for c in aux]
        return (
            [["implementer", "write", f] for f in task["allowed_files"]]
            + [["implementer", "run", test_command or self.task_pytest_words(task)]]
            + [["conductor", "write", INDEX]]
            + [["conductor", "run", r] for r in runs]
            + [["conductor", "agent", "hb:implementer"], ["conductor", "agent", "hb:reviewer"]]
        )

    def of(self, entries, who, kind):
        return [e["target"] for e in entries if e["who"] == who and e["kind"] == kind]

    def commit_entries(self, entries):
        return [e for e in entries if e["kind"] == "run" and e["target"][:2] == ["git", "commit"]]

    def fake_records(self):
        """프로그램이 남기는 기록의 자리에 파일을 둔다. needs는 이 기록에 기대지 않으므로 내용은 모양만 맞춘다."""
        head = self.git("rev-parse", "HEAD").strip()
        self.write(WORK_DIR + "/state.json", json.dumps({
            "version": 1, "work": WORK, "tool": "claude-code", "tasks": {},
            "baseline": {"head": head, "branch": "main", "broken": [], "total": 1,
                         "record": "checks/001-baseline.json", "at": "2026-01-01T00:00:00Z"}}))
        self.write(WORK_DIR + "/checks/001-baseline.json", json.dumps({"total": 1, "seconds": 1}))
        self.write(WORK_DIR + "/logs/001-baseline.log", "1 passed\n")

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
        return (self.git("rev-parse", "HEAD"), self.git("branch", "--list"), self.git("ls-files", "-s"),
                self.git("status", "--porcelain=v1", "--untracked-files=all", "--ignored"))

    def record_paths(self):
        return [name for name in ("state.json", "checks", "logs")
                if os.path.exists(os.path.join(self.root, WORK_DIR, name))]

    def checked_words(self, target):
        """배포 낱말을 찾을 낱말들. 돌리는 환경이 정하는 앞머리(파이썬 경로, hb.py 경로, 저장소 경로)는 뺀다."""
        if target[:4] == self.hb_words("x")[:4]:
            return target[4:]
        if target[0] == sys.executable:
            return target[1:]
        return list(target)

    # --- C2: 목록이 꼭 맞는다 ---
    def test_c2_task_list_with_commit_message_is_exactly_the_entries_of_that_task(self):
        entries = self.dev("01", "--commit-message", MESSAGE)
        self.assertSame(triples(entries), self.want(TASK_A, MESSAGE))

    def test_c2_other_task_list_without_commit_message_is_exactly_its_own_entries(self):
        entries = self.dev("02")
        self.assertSame(triples(entries), self.want(TASK_B))

    def test_c2_implementer_gets_one_write_per_allowed_file_and_only_the_task_test_command(self):
        for task in (TASK_A, TASK_B):
            entries = self.dev(task["id"])
            self.assertSame(self.of(entries, "implementer", "write"), task["allowed_files"], task["id"])
            self.assertSame(self.of(entries, "implementer", "run"), [self.task_pytest_words(task)], task["id"])
            mine = [e for e in entries if e["who"] == "implementer"]
            self.assertEqual(len(mine), len(task["allowed_files"]) + 1, mine)  # 그 밖의 항목은 없다

    def test_c2_conductor_harness_commands_are_the_six_task_commands_word_for_word(self):
        for task in (TASK_A, TASK_B):
            entries = self.dev(task["id"])
            calls = [e for e in entries if e["kind"] == "run" and is_hb_call(e["target"])]
            self.assertSame([e["target"] for e in calls], self.want_harness(task), task["id"])
            for entry in calls:
                self.assertEqual(entry["who"], "conductor", entry)
                self.assertNotIn("baseline", entry["target"], entry)  # 바탕 검사와 바탕 갈래는 할 일의 것이 아니다
                self.assertNotIn("--baseline", entry["target"], entry)
                self.assertNotIn("review", entry["target"], entry)

    def test_c2_conductor_git_commands_are_reads_review_guards_diff_log_adds_and_commit_word_for_word(self):
        for task in (TASK_A, TASK_B):
            entries = self.dev(task["id"], "--commit-message", MESSAGE)
            git_runs = [e for e in entries if e["kind"] == "run" and e["target"][0] == "git"]
            self.assertSame([e["target"] for e in git_runs], self.want_git(task, MESSAGE), task["id"])
            for entry in git_runs:
                self.assertEqual(entry["who"], "conductor", entry)

    def test_c2_diff_log_is_a_run_entry_into_the_task_log_and_not_a_write_entry(self):
        entries = self.dev("02")
        self.assertIn(self.diff_log_command(TASK_B), self.of(entries, "conductor", "run"), entries)
        logs = [e for e in entries if e["kind"] == "write" and inside(e["target"], WORK_DIR + "/logs")]
        self.assertEqual(logs, [])

    def test_c2_conductor_writes_only_index_and_calls_implementer_and_reviewer_once_each(self):
        for task in (TASK_A, TASK_B):
            entries = self.dev(task["id"])
            self.assertEqual(self.of(entries, "conductor", "write"), [INDEX], task["id"])
            agents = [e for e in entries if e["kind"] == "agent"]
            self.assertSame(triples(agents), [["conductor", "agent", "hb:implementer"],
                                               ["conductor", "agent", "hb:reviewer"]], task["id"])
            self.assertEqual([e for e in entries if e["kind"] == "skill"], [], task["id"])

    # --- C2: 다른 할 일의 것이 섞이지 않는다 ---
    def test_c2_each_task_list_has_no_file_test_or_log_of_the_other_task(self):
        for own, other in ((TASK_A, TASK_B), (TASK_B, TASK_A)):
            entries = self.dev(own["id"], "--commit-message", MESSAGE)
            for mark in MARKS[own["id"]]:  # 자기 것은 있다 (없는 것만 봐서 통과하지 않게)
                self.assertTrue(mentioning(entries, mark), (own["id"], mark))
            for mark in MARKS[other["id"]]:
                self.assertEqual(mentioning(entries, mark), [], (own["id"], mark))
            task_values = [t[t.index("--task") + 1] for t in self.of(entries, "conductor", "run") if "--task" in t]
            self.assertEqual(task_values, [own["id"]] * 6, entries)
            for target in self.of(entries, "implementer", "write"):
                self.assertIn(target, own["allowed_files"], target)
                self.assertNotIn(target, other["allowed_files"], target)

    # --- C2: 할 일 목록이 바뀌면 출력이 따라 바뀐다 ---
    def test_c2_changing_allowed_files_changes_writes_adds_commit_and_diff_log(self):
        before = self.dev("01", "--commit-message", MESSAGE)
        self.assertSame(triples(before), self.want(TASK_A, MESSAGE))
        new_files = ["gamma_mod_3158.py", "tests/test_alpha_7731.py", "notes/gamma_3158.txt"]
        new_task = changed_task(TASK_A, allowed_files=new_files)
        self.set_tasks(new_task, TASK_B)
        after = self.dev("01", "--commit-message", MESSAGE)
        self.assertSame(self.of(after, "implementer", "write"), new_files)
        runs = self.of(after, "conductor", "run")
        self.assertIn(["git", "add", *new_files], runs, after)
        self.assertIn(["git", "commit", "-m", MESSAGE, "--", *new_files, WORK_DIR], runs, after)
        self.assertIn(["git", "diff", "HEAD", "--", *new_files, ">", WORK_DIR + "/logs/01-impl-diff.log"], runs, after)
        self.assertEqual(mentioning(after, "alpha_mod_7731.py"), [])  # 빠진 파일은 어디에도 남지 않는다
        self.assertEqual(self.of(after, "implementer", "run"), [self.task_pytest_words(TASK_A)])  # 테스트 명령은 그대로
        self.assertSame(triples(after), self.want(new_task, MESSAGE))

    def test_c2_changing_check_args_changes_only_the_implementer_test_command(self):
        before = self.dev("01", "--commit-message", MESSAGE)
        new_task = changed_task(TASK_A, check_args=["tests/test_alpha_7731.py::test_edge_3158", "-x"])
        self.set_tasks(new_task, TASK_B)
        after = self.dev("01", "--commit-message", MESSAGE)
        self.assertEqual(self.of(after, "implementer", "run"),
                         [[sys.executable, "-m", "pytest", "tests/test_alpha_7731.py::test_edge_3158", "-x"]])
        self.assertSame(triples(after), self.want(new_task, MESSAGE))
        old = ["implementer", "run", self.task_pytest_words(TASK_A)]
        new = ["implementer", "run", self.task_pytest_words(new_task)]
        self.assertSame([t for t in triples(before) if t != old], [t for t in triples(after) if t != new])
        self.assertIn(old, triples(before))
        self.assertNotIn(old, triples(after))

    def test_c2_glob_in_allowed_files_is_listed_verbatim_and_not_expanded(self):
        self.write("docs/a_3158.md", "# a\n")
        self.write("docs/b_3158.md", "# b\n")
        new_task = changed_task(TASK_A, allowed_files=["alpha_mod_7731.py", "docs/*.md"])
        self.set_tasks(new_task, TASK_B)
        entries = self.dev("01", "--commit-message", MESSAGE)
        self.assertSame(self.of(entries, "implementer", "write"), ["alpha_mod_7731.py", "docs/*.md"])
        self.assertIn(["git", "add", "alpha_mod_7731.py", "docs/*.md"], self.of(entries, "conductor", "run"), entries)
        self.assertEqual(mentioning(entries, "a_3158.md") + mentioning(entries, "b_3158.md"), [])
        self.assertSame(triples(entries), self.want(new_task, MESSAGE))

    # --- C2: 커밋 메시지 ---
    def test_c2_commit_message_given_is_in_the_commit_command_and_no_entry_is_marked_missing(self):
        entries = self.dev("02", "--commit-message", MESSAGE)
        commits = self.commit_entries(entries)
        self.assertEqual([e["target"] for e in commits],
                         [["git", "commit", "-m", MESSAGE, "--", *TASK_B["allowed_files"], WORK_DIR]])
        self.assertEqual(commits[0]["who"], "conductor", commits)
        self.assertEqual([e for e in entries if "missing" in e], [])
        self.assertEqual(mentioning(entries, MESSAGE_SLOT), [])  # 글을 받았으면 자리 표시가 남지 않는다

    def test_c2_commit_message_with_closing_paren_and_spaces_stays_one_word_verbatim(self):
        for message in ("fix(sub): 빼기 (할 일 01) 끝", "a ) b  c", " 앞뒤 공백 )"):
            entries = self.dev("01", "--commit-message", message)
            commits = self.commit_entries(entries)
            self.assertEqual([e["target"] for e in commits],
                             [["git", "commit", "-m", message, "--", *TASK_A["allowed_files"], WORK_DIR]], message)
            self.assertNotIn("missing", commits[0], commits)
            self.assertSame(triples(entries), self.want(TASK_A, message), message)

    def test_c2_commit_without_message_has_the_slot_and_is_marked_missing_commit_message(self):
        entries = self.dev("01")
        commits = self.commit_entries(entries)
        self.assertEqual([e["target"] for e in commits],
                         [["git", "commit", "-m", MESSAGE_SLOT, "--", *TASK_A["allowed_files"], WORK_DIR]])
        self.assertEqual(commits[0].get("missing"), "commit-message", commits)
        # 표시는 커밋 항목 하나에만 있다
        self.assertEqual([e["target"] for e in entries if "missing" in e], [commits[0]["target"]])

    def test_c2_empty_commit_message_is_the_same_as_no_message(self):
        entries = self.dev("01", "--commit-message", "")
        commits = self.commit_entries(entries)
        self.assertEqual([e["target"] for e in commits],
                         [["git", "commit", "-m", MESSAGE_SLOT, "--", *TASK_A["allowed_files"], WORK_DIR]])
        self.assertEqual(commits[0].get("missing"), "commit-message", commits)
        self.assertEqual([e["target"] for e in entries if "missing" in e], [commits[0]["target"]])
        for entry in entries:  # 빈 글이 명령의 낱말로 나가지 않는다
            self.assertNotIn("", words(entry), entry)
        self.assertSame(triples(entries), self.want(TASK_A))  # 받지 못했을 때의 목록과 꼭 같다
        # 글을 준 경우와는 다르다 (빈 글만 받지 못한 것으로 친다)
        given = self.commit_entries(self.dev("01", "--commit-message", MESSAGE))
        self.assertEqual([e["target"] for e in given],
                         [["git", "commit", "-m", MESSAGE, "--", *TASK_A["allowed_files"], WORK_DIR]])
        self.assertNotIn("missing", given[0], given)

    # --- C2: 실행기가 pytest일 때 계약에 command가 함께 있어도 pytest 명령이다 ---
    def test_c2_pytest_runner_with_command_in_contract_still_uses_python_m_pytest(self):
        self.set_contract(command=[JEST_COMMAND, "--ci"])  # runner는 pytest 그대로다
        for task in (TASK_A, TASK_B):
            entries = self.dev(task["id"], "--commit-message", MESSAGE)
            self.assertEqual(self.of(entries, "implementer", "run"),
                             [[sys.executable, "-m", "pytest", *task["check_args"]]], task["id"])
            self.assertEqual(mentioning(entries, JEST_COMMAND), [], task["id"])  # 계약의 command는 어디에도 없다
            self.assertSame(triples(entries), self.want(task, MESSAGE), task["id"])

    # --- C2: 실행기가 pytest가 아닐 때 ---
    def test_c2_non_pytest_runner_test_command_is_contract_command_then_check_args(self):
        self.use_jest_contract()
        for task in (TASK_A, TASK_B):
            entries = self.dev(task["id"], "--commit-message", MESSAGE)
            command = [JEST_COMMAND, "--ci", *task["check_args"]]
            self.assertEqual(self.of(entries, "implementer", "run"), [command], task["id"])
            self.assertEqual([e for e in entries if e["kind"] == "run" and "pytest" in e["target"]], [], task["id"])
            # 하네스 명령은 그대로 needs를 돌린 파이썬으로 부른다
            self.assertSame(triples(entries), self.want(task, MESSAGE, test_command=command), task["id"])

    # --- C2: 검사 기록에 기대지 않는다, 없는 번호 ---
    def test_c2_task_list_is_given_before_baseline_and_is_the_same_with_any_state_json(self):
        self.assertEqual(self.record_paths(), [])
        before = self.dev("01", "--commit-message", MESSAGE)  # 바탕 검사 전(state.json 없음)에도 낸다
        self.assertSame(triples(before), self.want(TASK_A, MESSAGE))
        self.assertEqual(self.record_paths(), [])
        self.fake_records()
        self.assertSame(triples(self.dev("01", "--commit-message", MESSAGE)), triples(before), "기록이 있을 때")
        self.write(WORK_DIR + "/state.json", "{ 읽을 수 없는 기록")
        self.assertSame(triples(self.dev("01", "--commit-message", MESSAGE)), triples(before), "기록이 깨졌을 때")

    def test_c2_unknown_task_number_stops(self):
        self.dev("01")  # 있는 번호는 낸다
        self.dev("02")
        for task_id in ("09", "1", "03"):
            rc, out = self.needs("dev", "--task", task_id)
            self.assertStop(rc, out)
            rc, out = self.needs("dev", "--task", task_id, "--commit-message", MESSAGE)
            self.assertStop(rc, out)

    # --- C2: --task 없는 개발 단계는 그대로 ---
    def test_c2_dev_without_task_is_still_only_the_start_list(self):
        want = [
            ["conductor", "run", ["git", "status"]],
            ["conductor", "run", self.hb_words("preflight")],
            ["conductor", "run", self.hb_words("baseline")],
            ["conductor", "write", INDEX],
        ]
        entries = self.entries("dev")
        self.assertSame(triples(entries), want)
        for mark in MARKS["01"] + MARKS["02"] + ["--task", "hb:implementer", "hb:reviewer"]:
            self.assertEqual(mentioning(entries, mark), [], mark)
        self.assertEqual([e for e in entries if "missing" in e], [])
        self.set_contract(aux=VALID_AUX)  # 부가 검사는 할 일의 커밋 때 것이라 시작할 때의 목록에 없다
        self.assertSame(triples(self.entries("dev")), want, "aux가 있는 계약")

    # --- C3: 없어야 할 것 ---
    def test_c3_task_list_has_no_push_merge_deploy_gh_or_write_and_add_outside_task_files_and_work_folder(self):
        self.set_contract(aux=VALID_AUX)
        for task, args in ((TASK_A, ("--commit-message", MESSAGE)), (TASK_B, ())):
            entries = self.dev(task["id"], *args)
            runs = [e for e in entries if e["kind"] == "run"]
            self.assertGreaterEqual(len(runs), 10, entries)  # 볼 명령이 있다
            for entry in runs:
                target = entry["target"]
                for word in FORBIDDEN_WORDS:
                    self.assertNotIn(word, target, entry)
                self.assertEqual([w for w in self.checked_words(target) if "deploy" in w.lower() or "배포" in w],
                                 [], entry)
                self.assertNotEqual(target[0], "gh", entry)
                for word in ("-A", "--all", "-a", "-am", "-f", "--force", "--amend", "--no-verify"):
                    if target[0] == "git":
                        self.assertNotIn(word, target, entry)
            adds = [e["target"] for e in runs if e["target"][:2] == ["git", "add"]]
            self.assertSame(adds, [["git", "add", *task["allowed_files"]], ["git", "add", WORK_DIR]], task["id"])
            writes = [e["target"] for e in entries if e["kind"] == "write"]
            self.assertSame(writes, task["allowed_files"] + [INDEX], task["id"])

    def test_c3_reviewer_is_called_but_has_no_write_run_or_any_other_entry(self):
        for task, args in ((TASK_A, ("--commit-message", MESSAGE)), (TASK_B, ())):
            entries = self.dev(task["id"], *args)
            self.assertIn(["conductor", "agent", "hb:reviewer"], triples(entries))  # 검토자를 부르는 목록이다
            self.assertEqual([e for e in entries if e["who"] == "reviewer"], [], task["id"])

    def test_c3_implementer_has_no_commit_add_harness_command_or_work_folder_write(self):
        self.set_contract(aux=VALID_AUX)
        for task, args in ((TASK_A, ("--commit-message", MESSAGE)), (TASK_B, ())):
            entries = self.dev(task["id"], *args)
            mine = [e for e in entries if e["who"] == "implementer"]
            self.assertEqual(sorted({e["kind"] for e in mine}), ["run", "write"], mine)
            for entry in mine:
                if entry["kind"] == "write":
                    self.assertIn(entry["target"], task["allowed_files"], entry)
                    self.assertFalse(inside(entry["target"], ".harness"), entry)
                else:
                    self.assertEqual(entry["target"], self.task_pytest_words(task), entry)
                    self.assertNotEqual(entry["target"][0], "git", entry)
                    self.assertFalse(is_hb_call(entry["target"]), entry)
                    self.assertNotIn(entry["target"], [list(c) for c in VALID_AUX], entry)

    # --- C4: 부가 검사 ---
    def test_c4_aux_commands_are_conductor_run_entries_word_for_word(self):
        self.set_contract(aux=VALID_AUX)
        entries = self.dev("01", "--commit-message", MESSAGE)
        runs = self.of(entries, "conductor", "run")
        for command in VALID_AUX:
            self.assertEqual(runs.count(command), 1, (command, runs))
            self.assertNotIn(command, self.of(entries, "implementer", "run"), command)
        self.assertSame(triples(entries), self.want(TASK_A, MESSAGE, aux=VALID_AUX))

    def test_c4_same_aux_command_twice_is_listed_twice(self):
        self.set_contract(aux=[["lint-tool-5521", "."], ["lint-tool-5521", "."]])
        entries = self.dev("02")
        self.assertEqual(self.of(entries, "conductor", "run").count(["lint-tool-5521", "."]), 2, entries)

    def test_c4_list_with_aux_differs_from_list_without_aux_only_by_the_aux_entries(self):
        without = self.dev("02", "--commit-message", MESSAGE)
        self.assertSame(triples(without), self.want(TASK_B, MESSAGE))  # aux가 없으면 부가 검사 항목이 없다
        self.set_contract(aux=VALID_AUX)
        with_aux = self.dev("02", "--commit-message", MESSAGE)
        added = [t for t in triples(with_aux) if t not in triples(without)]
        self.assertSame(added, [["conductor", "run", c] for c in VALID_AUX])
        self.assertEqual(len(with_aux), len(without) + len(VALID_AUX))

    def assertAuxStops(self, aux):
        """모양이 맞는 aux에서는 목록을 내고, 이 aux에서는 aux를 이유로 멈춘다. 이유를 돌려준다."""
        self.set_contract(aux=VALID_AUX)
        self.dev("01", "--commit-message", MESSAGE)
        self.set_contract(aux=aux)
        rc, out = self.needs("dev", "--task", "01", "--commit-message", MESSAGE)
        self.assertStop(rc, out)
        self.assertIn("aux", out["reason"], out)
        return out["reason"]

    def test_c4_aux_that_is_a_string_stops(self):
        self.assertAuxStops(BAD_AUX["목록이 아님 (문자열)"])

    def test_c4_aux_that_is_an_object_stops(self):
        self.assertAuxStops(BAD_AUX["목록이 아님 (사전)"])

    def test_c4_aux_that_is_a_number_stops(self):
        # 원소를 돌 수 없는 값이다. 죽지 않고 판정(JSON 한 줄)을 내며 멈춘다
        self.assertAuxStops(BAD_AUX["목록이 아님 (숫자)"])

    def test_c4_aux_that_is_an_empty_object_stops(self):
        # 비어 있어도 목록이 아니면 틀린 것이다. "없음"으로 받아들이지 않는다
        self.assertAuxStops(BAD_AUX["목록이 아님 (빈 사전)"])

    def test_c4_aux_that_is_an_empty_string_stops(self):
        self.assertAuxStops(BAD_AUX["목록이 아님 (빈 문자열)"])

    def test_c4_aux_command_that_is_not_a_list_stops(self):
        self.assertAuxStops(BAD_AUX["명령이 목록이 아님"])

    def test_c4_aux_empty_command_stops(self):
        self.assertAuxStops(BAD_AUX["빈 명령"])

    def test_c4_aux_word_that_is_not_a_string_stops(self):
        self.assertAuxStops(BAD_AUX["낱말이 문자열이 아님"])

    def test_c4_aux_empty_word_stops(self):
        self.assertAuxStops(BAD_AUX["빈 낱말"])

    def test_c4_malformed_aux_reason_tells_which_item_is_wrong(self):
        # 명령 수와 틀린 값은 같고 틀린 자리만 다른 두 계약이면 이유도 달라야 한다
        # (어느 명령이 틀렸는지가 이유에 드러난다. 문구는 정하지 않는다)
        self.assertEqual(sorted(BAD_AUX_PAIRS), ["낱말이 문자열이 아님", "명령이 목록이 아님", "빈 낱말"])
        for label, (first, second) in BAD_AUX_PAIRS.items():
            self.assertEqual(len(first), len(second), label)  # 명령 수가 같다
            self.assertNotEqual(first, second, label)
            first_reason = self.assertAuxStops(first)  # 이유에 aux라는 글자가 있는지는 도우미가 본다
            second_reason = self.assertAuxStops(second)
            self.assertNotEqual(first_reason, second_reason, label)

    def test_c4_malformed_aux_does_not_change_preflight_verdict(self):
        calls = (["preflight", "--work", WORK], ["preflight", "--work", WORK, "--task", "01"])
        before = [self.hb(*call) for call in calls]
        for rc, out in before:
            self.assertIn("outcome", out, out)  # 시작 전 검증이 낸 판정이다 (계약을 읽다 멈춘 것이 아니다)
        self.assertEqual(len(BAD_AUX), 9)
        for label, aux in BAD_AUX.items():
            self.set_contract(aux=aux)
            self.assertEqual([self.hb(*call) for call in calls], before, label)
        self.set_contract(aux=VALID_AUX)
        self.assertEqual([self.hb(*call) for call in calls], before, "모양이 맞는 aux")

    # --- C1: 아무것도 만들거나 고치지 않음 ---
    def test_c1_task_list_leaves_repo_and_work_folder_files_and_contents_unchanged(self):
        self.write("alpha_mod_7731.py", "def add(a, b):\n    return a + b\n\n# 커밋하지 않은 변경\n")
        self.write("untracked_3158.txt", "새 파일\n")
        self.assertEqual(self.record_paths(), [])
        cases = [("aux 없음", None, ["ok", "ok", "ok", "stop"]),
                 ("모양이 맞는 aux", VALID_AUX, ["ok", "ok", "ok", "stop"])]
        cases += [("모양이 틀린 aux: " + name, bad, ["stop", "stop", "stop", "stop"]) for name, bad in BAD_AUX.items()]
        self.assertEqual(len(cases), 2 + 9)
        for label, aux, verdicts in cases:
            if aux is not None:
                self.set_contract(aux=aux)
            before = (self.repo_tree(), self.git_state())
            runs = [
                self.needs("dev", "--task", "01"),
                self.needs("dev", "--task", "01", "--commit-message", MESSAGE),
                self.needs("dev", "--task", "02", "--commit-message", MESSAGE),
                self.needs("dev", "--task", "09", "--commit-message", MESSAGE),
            ]
            self.assertEqual([out.get("verdict") for _, out in runs], verdicts, (label, runs))
            after = (self.repo_tree(), self.git_state())
            self.assertEqual(sorted(after[0][0]), sorted(before[0][0]), label)  # 파일 목록
            self.assertEqual(after[0][1], before[0][1], label)  # 폴더 목록
            self.assertEqual(after[0][0], before[0][0], label)  # 파일 내용
            self.assertEqual(after[1], before[1], label)  # 커밋, 브랜치, 인덱스, 작업 트리 상태
            self.assertEqual(self.record_paths(), [], label)  # 변경 기록(logs/)도 만들지 않는다. 명령을 적을 뿐이다

    # --- C3: 작업 이름이 폴더 이름 하나가 아니면 멈춘다 (앞 할 일에서 넘어온 것) ---
    def place_task_lists_where_bad_names_point(self):
        """틀린 이름이 가리키는 폴더에도 할 일 목록을 둔다. 이름을 보지 않으면 목록이 나갈 수 있게 한다."""
        for folder in (".", ".harness", ".harness/artifacts", WORK_ROOT, WORK_ROOT + "/a/b"):
            self.set_tasks(TASK_A, TASK_B, work_dir=folder)
            self.write(folder + "/INDEX.md", "# 진행표\n\n상태: 확정\n")
        self.commit("다른 폴더의 할 일 목록")

    def test_c3_work_name_that_is_not_one_folder_name_stops_in_every_stage(self):
        self.place_task_lists_where_bad_names_point()
        for stage in STAGES:
            self.entries(stage)  # 폴더 이름 하나면 낸다
        for name in BAD_WORK_NAMES:
            for stage in STAGES:
                rc, out = self.needs(stage, work=name)
                self.assertStop(rc, out)
                if stage == "plan":
                    self.assertIn(BAD_WORK_NAME_REASON, out["reason"], (name, out))

    def test_c3_work_name_that_is_not_one_folder_name_stops_for_a_task_list_too(self):
        self.place_task_lists_where_bad_names_point()
        self.dev("01", "--commit-message", MESSAGE)  # 폴더 이름 하나면 낸다
        for name in BAD_WORK_NAMES:
            rc, out = self.needs("dev", "--task", "01", work=name)
            self.assertStop(rc, out)
            rc, out = self.needs("dev", "--task", "01", "--commit-message", MESSAGE, work=name)
            self.assertStop(rc, out)


if __name__ == "__main__":
    unittest.main()
