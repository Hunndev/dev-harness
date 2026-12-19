"""changes 명령의 테스트: 평가가 읽을 변경 기록(시작 커밋부터 지금 커밋까지, 작업 폴더 밖)을 logs/에 쓴다.

임시 git 저장소에 작은 가짜 제품을 만들고 실제 hb.py를 subprocess로 부른다. 시작 커밋은 진짜 바탕 검사가
state.json에 적은 것(baseline.head)이다. changes는 검사를 돌리지 않지만 바탕 검사가 pytest를 돌린다.
- C10: ok, base, head, paths, diff. 변경 기록에는 작업 폴더 밖의 변경만 있다. 바뀐 것이 없으면 빈 목록과 빈 파일.
- C11: state.json 없음, 작업 폴더 밖의 커밋되지 않은 변경, 시작 커밋이 조상이 아님, logs/가 git 제외가 아님이면
       stop이고 변경 기록 파일을 쓰지 않는다.
- C12: state.json과 checks/가 그대로다. UTF-8이 아닌 파일의 변경도 바이트 그대로 남는다
       (test_hb_setup_fix_nonutf8.py의 방식: latin-1 파일, NUL이 없어 git은 글자 파일로 본다).
- C13: needs --stage eval이 낸 changes 명령을 글자 그대로 돌릴 수 있다 (목록과 규칙의 글자는 test_hb_needs*.py가 본다).

멈춤의 이유 글자: 할 일 본문이 기존 문구와 기존 도우미를 쓰라고 했다. 그래서 state.json이 없을 때는
"바탕 검사를 먼저 돌려야 함", logs/는 "git 제외 목록에 없음"(logs_not_ignored), 조상은 "조상이 아님"을 본다.
커밋되지 않은 변경은 이유 글자를 정하지 않고 dirty 칸만 본다.
실행: <테스트 환경의 python> -m pytest tests/test_hb_changes.py   (pytest가 깔린 파이썬이어야 함)
"""
import glob
import importlib.util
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
WORK = "w1"
WORK_DIR = ".harness/artifacts/work/" + WORK

CHECKS = {
    "version": 1,
    "runner": "pytest",
    "full_args": ["-q"],
    "timeout_seconds": 120,
    "test_globs": ["test_*.py", "conftest.py"],
}
TASK = {
    "id": "01", "title": "빼기", "kind": "feature", "criteria": ["C1"],
    "allowed_files": ["app.py", "new_mod.py", "old.txt"], "check_args": ["tests/test_app.py"],
}
GITIGNORE = "logs/\n__pycache__/\n.pytest_cache/\n"
BASE_APP = "def add(a, b):\n    return a + b\n"
CHANGED_APP = BASE_APP + "# changed 7719\n"
NEW_MOD = "def sub(a, b):\n    return a - b\n"
OLD_TEXT = "remove me 5512\n"
SPEC = "# 설명서\n\n- C1 빼기\n"
# 작업 폴더의 변경에만 든 글. 변경 기록에 나오면 안 된다
WORK_MARK = "작업폴더표식_8841"
# latin-1 파일 (NUL이 없어 git은 글자 파일로 본다)
NAMES = "data/names.txt"
NAMES_BEFORE = b"name;city\nAnna;Berlin\nJos\xe9;\n"
NAMES_AFTER = b"name;city\nAnna;Berlin\nJos\xe9;Montr\xe9al\n"
CITIES = "data/cities.txt"
CITIES_BODY = b"city\nMontr\xe9al\nQu\xe9bec\n"

NO_STATE = "바탕 검사를 먼저 돌려야 함"
NOT_ANCESTOR = "조상이 아님"
LOGS_NOT_IGNORED = "git 제외 목록에 없음"
OUT_KEYS = ("verdict", "base", "head", "paths", "diff", "summary")


@unittest.skipUnless(importlib.util.find_spec("pytest"), "pytest가 깔린 파이썬으로 돌려야 함")
class ChangesCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="hb-changes-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.write(".gitignore", GITIGNORE)
        self.write("conftest.py", "")
        self.write("app.py", BASE_APP)
        self.write("old.txt", OLD_TEXT)
        self.write(NAMES, NAMES_BEFORE)
        self.write("tests/test_app.py", "from app import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n")
        self.write(".harness/docs/checks.json", json.dumps(CHECKS))
        self.write(WORK_DIR + "/spec.md", SPEC)
        self.write(WORK_DIR + "/tasks.json", json.dumps({"work": WORK, "tasks": [TASK]}, ensure_ascii=False))
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "start")

    # --- 도우미 ---
    def git(self, *args):
        r = subprocess.run(["git", *args], cwd=self.root, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout  # 바이트 그대로

    def head(self):
        return self.git("rev-parse", "HEAD").decode().strip()

    def path(self, rel):
        return os.path.join(self.root, rel)

    def write(self, rel, content):
        os.makedirs(os.path.dirname(self.path(rel)), exist_ok=True)
        with open(self.path(rel), "wb") as f:
            f.write(content if isinstance(content, bytes) else content.encode("utf-8"))

    def read_bytes(self, rel):
        with open(self.path(rel), "rb") as f:
            return f.read()

    def commit(self, msg, *paths):
        """적어 준 경로만 올려 커밋한다 (지운 파일 포함). 이름의 글자가 글롭으로 읽히지 않게 글자 그대로 준다."""
        self.git("--literal-pathspecs", "add", "--", *paths)
        self.git("commit", "-q", "-m", msg)
        return self.head()

    def last_json(self, r):
        stdout = r.stdout.decode("utf-8", "replace")
        try:
            out = json.loads(stdout.strip().splitlines()[-1])
        except (IndexError, ValueError):
            self.fail("hb가 판정을 내지 않음: rc=%s out=%r err=%r"
                      % (r.returncode, stdout[-300:], r.stderr.decode("utf-8", "replace")[-600:]))
        self.assertIsInstance(out, dict, out)
        return out

    def run_words(self, words):
        # 크기가 같은 변경이 같은 초에 쓰이면 옛 .pyc가 쓰여 깨진 동작이 가려지므로 바이트코드를 쓰지 않는다.
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run(words, cwd=self.root, capture_output=True, env=env)
        return r.returncode, self.last_json(r)

    def hb(self, *args):
        return self.run_words([sys.executable, HB, "--repo", self.root, *args])

    def changes(self):
        return self.hb("changes", "--work", WORK)

    def baseline(self):
        """진짜 바탕 검사. 시작 커밋(baseline.head)을 돌려준다."""
        rc, out = self.hb("baseline", "--work", WORK)
        self.assertEqual((rc, out["verdict"]), (0, "ok"), out)
        base = self.state()["baseline"]["head"]
        self.assertEqual(base, self.head())
        return base

    def state(self):
        return json.loads(self.read_bytes(WORK_DIR + "/state.json").decode("utf-8"))

    def folder(self, name):
        """작업 폴더의 name 폴더 아래 모든 파일의 {상대 경로: 내용}. 폴더가 없으면 빈 사전."""
        base, found = self.path(WORK_DIR + "/" + name), {}
        for at, _, filenames in os.walk(base):
            for filename in filenames:
                full = os.path.join(at, filename)
                with open(full, "rb") as f:
                    found[os.path.relpath(full, base)] = f.read()
        return found

    def change_logs(self):
        """작업 폴더의 logs/에 있는 변경 기록 파일의 이름들 (확장자가 달라도 잡는다)."""
        return sorted(os.path.basename(p) for p in glob.glob(self.path(WORK_DIR + "/logs/changes-*")))

    def git_state(self):
        """커밋, 브랜치, 올려 둔 것(인덱스), 작업 트리의 상태 (git 제외 파일은 빼고)."""
        return (self.git("rev-parse", "HEAD"), self.git("branch", "--list"), self.git("ls-files", "-s"),
                self.git("status", "--porcelain=v1", "--untracked-files=all"))

    def commit_product_changes(self):
        """바탕 검사 뒤의 커밋 둘: 고친 파일, 새 파일, 지운 파일, 그리고 작업 폴더의 변경. 지금 커밋을 돌려준다."""
        self.write("app.py", CHANGED_APP)
        self.write("new_mod.py", NEW_MOD)
        self.commit("고침과 새 파일", "app.py", "new_mod.py")
        os.remove(self.path("old.txt"))
        self.write(WORK_DIR + "/spec.md", SPEC + "- " + WORK_MARK + "\n")
        self.write(WORK_DIR + "/INDEX.md", "# 진행표\n\n" + WORK_MARK + "\n")
        return self.commit("지움과 작업 폴더", "old.txt", WORK_DIR + "/spec.md", WORK_DIR + "/INDEX.md")

    def assert_ok(self, rc, out):
        self.assertEqual((rc, out.get("verdict")), (0, "ok"), out)
        for key in OUT_KEYS:
            self.assertIn(key, out, out)
        return out

    def assert_stop(self, rc, out, words=None):
        """멈추고, 변경 기록 파일을 쓰지 않았다."""
        self.assertNotEqual(rc, 0, out)
        self.assertEqual(out.get("verdict"), "stop", out)
        self.assertIsInstance(out.get("reason"), str, out)
        self.assertTrue(out["reason"].strip(), out)
        if words is not None:
            self.assertIn(words, out["reason"], out)
        self.assertEqual(self.change_logs(), [], "멈출 때는 변경 기록 파일을 쓰면 안 됨")

    def diff_of(self, out):
        """출력의 diff가 가리키는 파일(작업 폴더 기준 경로)의 바이트. 이름이 logs/changes-<head 앞 12자>.diff.log 인지도 본다."""
        self.assertEqual(out["diff"], "logs/changes-%s.diff.log" % out["head"][:12], out)
        full = self.path(WORK_DIR + "/" + out["diff"])
        self.assertTrue(os.path.isfile(full), "변경 기록 파일이 없음: " + out["diff"])
        return self.read_bytes(WORK_DIR + "/" + out["diff"])

    def assert_summary(self, out, count):
        """summary에 바뀐 파일 수와 변경 기록의 경로가 있다."""
        self.assertIsInstance(out["summary"], str, out)
        self.assertIn(out["diff"], out["summary"], out)
        rest = out["summary"].replace(out["diff"], " ")  # 경로에 든 숫자는 세지 않는다
        self.assertIn(count, [int(n) for n in re.findall(r"\d+", rest)], out)

    # --- C10: 변경 기록 ---
    def test_c10_ok_with_base_head_paths_and_diff_of_the_commits_after_baseline(self):
        base = self.baseline()
        head = self.commit_product_changes()
        self.assertNotEqual(head, base)
        out = self.assert_ok(*self.changes())
        self.assertEqual(out["base"], base)
        self.assertEqual(out["base"], self.state()["baseline"]["head"])
        self.assertEqual(out["head"], head)
        self.assertTrue(re.fullmatch(r"[0-9a-f]{40}", out["head"]), out)
        # 고친 파일, 새 파일, 지운 파일. 작업 폴더의 파일은 없다
        self.assertEqual(sorted(out["paths"]), ["app.py", "new_mod.py", "old.txt"])
        self.assertEqual(len(out["paths"]), 3, out)
        self.assert_summary(out, 3)
        diff = self.diff_of(out)
        lines = diff.splitlines()
        self.assertIn(b"+# changed 7719", lines)
        self.assertIn(b"+def sub(a, b):", lines)
        self.assertIn(b"-remove me 5512", lines)
        for name in (b"app.py", b"new_mod.py", b"old.txt"):
            self.assertIn(name, diff)
        self.assertNotIn(b"-def add(a, b):", lines, "바뀌지 않은 줄이 빠진 줄로 나오면 안 됨")
        # 작업 폴더의 변경은 없다
        self.assertNotIn(WORK_MARK.encode("utf-8"), diff)
        self.assertNotIn(b".harness/", diff)
        self.assertNotIn(b"spec.md", diff)
        self.assertEqual(self.change_logs(), [os.path.basename(out["diff"])])

    def test_c10_no_commit_after_baseline_is_ok_with_empty_paths_and_an_empty_diff_file(self):
        base = self.baseline()
        out = self.assert_ok(*self.changes())
        self.assertEqual((out["base"], out["head"]), (base, base))
        self.assertEqual(out["paths"], [])
        self.assertEqual(self.diff_of(out), b"")
        self.assert_summary(out, 0)

    def test_c10_only_work_folder_commits_after_baseline_is_ok_with_empty_paths_and_an_empty_diff_file(self):
        base = self.baseline()
        self.write(WORK_DIR + "/spec.md", SPEC + "- " + WORK_MARK + "\n")
        head = self.commit("작업 폴더만", WORK_DIR + "/spec.md")
        out = self.assert_ok(*self.changes())
        self.assertEqual((out["base"], out["head"]), (base, head))
        self.assertNotEqual(head, base)
        self.assertEqual(out["paths"], [])
        self.assertEqual(self.diff_of(out), b"")

    def test_c10_uncommitted_work_folder_change_does_not_stop_and_is_not_in_the_diff(self):
        self.baseline()
        self.commit_product_changes()
        self.write(WORK_DIR + "/eval-01.md", "# 평가 01 (적는 중) " + WORK_MARK + "\n")
        self.write(WORK_DIR + "/spec.md", SPEC + "- 커밋하지 않은 줄\n")
        out = self.assert_ok(*self.changes())
        self.assertEqual(sorted(out["paths"]), ["app.py", "new_mod.py", "old.txt"])
        diff = self.diff_of(out)
        self.assertNotIn(b".harness/", diff)
        self.assertNotIn(WORK_MARK.encode("utf-8"), diff)

    def test_c10_renamed_file_is_listed_as_a_removed_and_an_added_path(self):
        self.baseline()
        os.rename(self.path("old.txt"), self.path("moved.txt"))
        self.commit("이름 바꿈", "old.txt", "moved.txt")
        out = self.assert_ok(*self.changes())
        self.assertEqual(sorted(out["paths"]), ["moved.txt", "old.txt"])
        lines = self.diff_of(out).splitlines()
        self.assertIn(b"-remove me 5512", lines)
        self.assertIn(b"+remove me 5512", lines)

    def test_c10_changed_file_whose_name_is_a_glob_does_not_pull_work_folder_changes_into_the_diff(self):
        """이름이 "*.md"인 파일이 바뀌어도, 그 이름이 글롭으로 읽혀 작업 폴더의 spec.md 변경이 변경 기록에 들어오지 않는다."""
        self.baseline()
        self.write("*.md", "별표파일_3307\n")
        self.write(WORK_DIR + "/spec.md", SPEC + "- " + WORK_MARK + "\n")
        self.commit("글롭 이름의 파일과 작업 폴더", "*.md", WORK_DIR + "/spec.md")
        out = self.assert_ok(*self.changes())
        self.assertEqual(out["paths"], ["*.md"])
        diff = self.diff_of(out)
        self.assertIn("+별표파일_3307".encode("utf-8"), diff.splitlines())
        self.assertNotIn(WORK_MARK.encode("utf-8"), diff)
        self.assertNotIn(b".harness/", diff)

    def test_c10_logs_folder_is_created_when_missing(self):
        self.baseline()
        self.commit_product_changes()
        shutil.rmtree(self.path(WORK_DIR + "/logs"), True)
        self.assertFalse(os.path.exists(self.path(WORK_DIR + "/logs")))
        out = self.assert_ok(*self.changes())
        self.assertIn(b"+# changed 7719", self.diff_of(out).splitlines())

    def test_c10_same_commit_twice_rewrites_the_same_file_and_a_new_commit_gets_its_own_file(self):
        self.baseline()
        self.commit_product_changes()
        first = self.assert_ok(*self.changes())
        body = self.diff_of(first)
        second = self.assert_ok(*self.changes())
        self.assertEqual(second, first)
        self.assertEqual(self.diff_of(second), body)
        self.assertEqual(self.change_logs(), [os.path.basename(first["diff"])])
        self.write("app.py", CHANGED_APP + "# again 4410\n")
        head = self.commit("한 번 더", "app.py")
        third = self.assert_ok(*self.changes())
        self.assertEqual(third["head"], head)
        self.assertEqual(third["base"], first["base"])
        self.assertNotEqual(third["diff"], first["diff"])
        lines = self.diff_of(third).splitlines()
        self.assertIn(b"+# again 4410", lines)
        self.assertIn(b"+# changed 7719", lines)  # 시작 커밋부터의 변경 전체다 (앞 기록 뒤의 것만이 아니다)

    # --- C11: 멈춤 ---
    def test_c11_stops_without_state_json_and_creates_no_record(self):
        self.write("app.py", CHANGED_APP)
        self.commit("바탕 검사 없이 고침", "app.py")
        rc, out = self.changes()
        self.assert_stop(rc, out, NO_STATE)
        for name in ("state.json", "checks", "logs"):
            self.assertFalse(os.path.exists(self.path(WORK_DIR + "/" + name)), name)

    def test_c11_stops_with_dirty_paths_when_there_is_an_uncommitted_change_outside_the_work_folder(self):
        self.baseline()
        self.commit_product_changes()
        state = self.read_bytes(WORK_DIR + "/state.json")
        self.write("app.py", CHANGED_APP + "# 커밋하지 않음\n")
        rc, out = self.changes()
        self.assert_stop(rc, out)
        self.assertEqual(out.get("dirty"), ["app.py"], out)
        self.write("extra_2290.py", "X = 1\n")  # git에 없는 새 파일도 커밋되지 않은 변경이다
        rc, out = self.changes()
        self.assert_stop(rc, out)
        self.assertEqual(out.get("dirty"), ["app.py", "extra_2290.py"], out)
        self.assertEqual(self.read_bytes(WORK_DIR + "/state.json"), state)
        # 되돌리면 낸다 (작업 폴더의 커밋되지 않은 변경은 걸리지 않는다)
        self.write("app.py", CHANGED_APP)
        os.remove(self.path("extra_2290.py"))
        self.write(WORK_DIR + "/INDEX.md", "# 진행표\n\n커밋하지 않은 줄\n")
        out = self.assert_ok(*self.changes())
        self.assertNotIn("dirty", out)

    def test_c11_stops_with_dirty_paths_when_a_change_is_staged_but_not_committed(self):
        self.baseline()
        self.write("app.py", CHANGED_APP)
        self.git("add", "app.py")
        rc, out = self.changes()
        self.assert_stop(rc, out)
        self.assertEqual(out.get("dirty"), ["app.py"], out)

    def test_c11_stops_when_the_baseline_commit_is_not_an_ancestor_of_head(self):
        self.write("app.py", BASE_APP + "# second 6603\n")
        self.commit("둘째 커밋", "app.py")
        base = self.baseline()
        self.git("reset", "-q", "--hard", "HEAD~1")  # 시작 커밋에서 벗어난 다른 줄기
        self.write("app.py", BASE_APP + "# other line 1178\n")
        head = self.commit("다른 줄기", "app.py")
        self.assertNotEqual(self.git("merge-base", base, head).decode().strip(), base)
        status = self.git("status", "--porcelain=v1", "--untracked-files=all").decode().splitlines()
        self.assertEqual([line for line in status if not line[3:].startswith(WORK_DIR + "/")], [])  # 밖은 깨끗하다
        rc, out = self.changes()
        self.assert_stop(rc, out, NOT_ANCESTOR)
        self.assertNotIn("dirty", out)

    def test_c11_stops_when_the_logs_folder_is_not_git_ignored(self):
        self.baseline()
        self.commit_product_changes()
        self.write(".gitignore", "__pycache__/\n.pytest_cache/\n")
        self.commit("logs를 git 제외에서 뺌", ".gitignore")
        logs = self.folder("logs")
        rc, out = self.changes()
        self.assert_stop(rc, out, LOGS_NOT_IGNORED)
        self.assertEqual(self.folder("logs"), logs)
        # 다시 제외하면 낸다
        self.write(".gitignore", GITIGNORE)
        self.commit("logs를 다시 git 제외로", ".gitignore")
        self.assert_ok(*self.changes())

    # --- C12: 기록을 건드리지 않음, 바이트 그대로 ---
    def test_c12_state_json_checks_and_git_state_are_the_same_after_changes(self):
        self.baseline()
        self.commit_product_changes()
        before = (self.read_bytes(WORK_DIR + "/state.json"), self.folder("checks"), self.git_state())
        logs = self.folder("logs")
        self.assertTrue(before[1], "바탕 검사 기록이 checks/에 있어야 함")
        out = self.assert_ok(*self.changes())
        after = (self.read_bytes(WORK_DIR + "/state.json"), self.folder("checks"), self.git_state())
        self.assertEqual(after[0], before[0], "state.json이 바뀌면 안 됨")
        self.assertEqual(sorted(after[1]), sorted(before[1]), "checks/의 파일 목록이 바뀌면 안 됨 (검사를 돌리지 않는다)")
        self.assertEqual(after[1], before[1])
        self.assertEqual(after[2], before[2], "커밋, 브랜치, 인덱스, 작업 트리 상태가 바뀌면 안 됨")
        # logs/에는 변경 기록 하나만 늘었다 (검사의 화면 기록이나 보고서가 늘지 않았다)
        now = self.folder("logs")
        name = os.path.basename(out["diff"])
        self.assertEqual(sorted(now), sorted(list(logs) + [name]))
        for old, body in logs.items():
            self.assertEqual(now[old], body, old)
        self.assertNotIn("record", out, out)
        self.assertNotIn("review", self.state())

    def test_c12_state_json_and_checks_are_the_same_after_a_stop(self):
        self.baseline()
        self.write("app.py", CHANGED_APP)  # 커밋하지 않은 변경으로 멈춘다
        before = (self.read_bytes(WORK_DIR + "/state.json"), self.folder("checks"), self.folder("logs"))
        rc, out = self.changes()
        self.assert_stop(rc, out)
        self.assertEqual((self.read_bytes(WORK_DIR + "/state.json"), self.folder("checks"), self.folder("logs")),
                         before)

    def test_c12_latin1_changes_are_kept_as_bytes(self):
        self.baseline()
        self.write(NAMES, NAMES_AFTER)
        self.write(CITIES, CITIES_BODY)
        self.commit("latin-1 파일을 고치고 더함", NAMES, CITIES)
        out = self.assert_ok(*self.changes())
        self.assertEqual(sorted(out["paths"]), [CITIES, NAMES])
        diff = self.diff_of(out)
        lines = diff.splitlines()
        self.assertIn(NAMES.encode(), diff)
        self.assertIn(CITIES.encode(), diff)
        self.assertIn(b"-Jos\xe9;", lines, "고치기 전 줄이 latin-1 바이트 그대로 있어야 함")
        self.assertIn(b"+Jos\xe9;Montr\xe9al", lines, "고친 뒤 줄이 latin-1 바이트 그대로 있어야 함")
        self.assertIn(b"+Montr\xe9al", lines)
        self.assertIn(b"+Qu\xe9bec", lines)
        self.assertNotIn(b"-Anna;Berlin", lines, "바뀌지 않은 줄은 빠지거나 더해진 줄로 나오면 안 됨")
        self.assertNotIn(b"+Anna;Berlin", lines)
        self.assertNotIn(b"\xef\xbf\xbd", diff, "읽을 수 없는 글자로 바뀌어 적히면 안 됨")
        self.assertNotIn("é".encode("utf-8"), diff, "UTF-8로 바뀌어 적히면 안 됨")

    # --- C13: 목록이 낸 changes 명령을 그대로 돌린다 ---
    def test_c13_changes_command_listed_by_needs_eval_has_no_commit_value_and_runs_as_listed(self):
        base = self.baseline()
        head = self.commit_product_changes()
        rc, listed = self.hb("needs", "--work", WORK, "--stage", "eval")
        self.assertEqual((rc, listed.get("verdict")), (0, "ok"), listed)
        runs = [e["target"] for e in listed["entries"] if e["kind"] == "run"]
        self.assertEqual([t for t in runs if t[:2] == ["git", "diff"]], [], runs)
        commands = [t for t in runs if any(os.path.basename(word) == "hb.py" for word in t)]
        self.assertEqual(len(commands), 1, runs)
        command = commands[0]
        self.assertEqual(command[-3:], ["changes", "--work", WORK], command)
        for value in (base, head, base[:12], head[:12]):  # 목록은 검사 기록을 읽지 않는다. 커밋 번호가 들어 있지 않다
            self.assertEqual([word for word in command if value in word], [], command)
        rc, out = self.run_words(command)  # 값을 끼워 넣지 않고 목록의 글자 그대로 돌린다
        self.assert_ok(rc, out)
        self.assertEqual((out["base"], out["head"]), (base, head))
        self.assertEqual(sorted(out["paths"]), ["app.py", "new_mod.py", "old.txt"])


if __name__ == "__main__":
    unittest.main()
