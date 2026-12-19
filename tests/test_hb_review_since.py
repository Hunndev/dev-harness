"""검수 검사(review)를 --since 없이 부를 때의 테스트.

test_hb_review.py처럼 임시 git 저장소에 작은 가짜 제품을 만들고 진짜 pytest로 검사를 돌린다.
할 일을 개발 문서의 순서대로 끝낸 뒤, 평가가 하는 일(평가 대상 커밋 위에 작업 폴더만 커밋)까지 만들고 검수를 부른다.
프로그램은 작업 폴더의 eval-*.md를 마지막으로 바꾼 커밋의 첫 부모를 평가 대상 커밋으로 쓴다.

멈춤의 이유 글자: 설명서가 "`--since`로 줘야 함"으로 적었다. 이유에 백틱을 넣었든 안 넣었든 받도록, 백틱을 지우고 견준다.
실행: <테스트 환경의 python> -m pytest tests/test_hb_review_since.py   (pytest가 깔린 파이썬이어야 함)
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HB = os.environ.get("HB_PATH") or os.path.join(HERE, "..", "bin", "hb.py")
WORK_ROOT = ".harness/artifacts/work"

CHECKS = {
    "version": 1,
    "runner": "pytest",
    "full_args": ["-q"],
    "timeout_seconds": 120,
    "test_globs": ["test_*.py", "conftest.py"],
}
SUB = {
    "id": "01", "title": "빼기", "kind": "feature", "criteria": ["C1"],
    "allowed_files": ["app.py", "tests/test_sub.py"], "check_args": ["tests/test_sub.py"],
}
MUL = {
    "id": "02", "title": "곱하기", "kind": "feature", "criteria": ["C2"],
    "allowed_files": ["app.py", "tests/test_mul.py"], "check_args": ["tests/test_mul.py"],
}
BASE_APP = "def add(a, b):\n    return a + b\n"
NEEDS_SINCE = "--since로 줘야 함"
CHANGED_AFTER_EVAL = "평가 뒤에 바뀐 것이 있음"
# 두 방식의 출력에서 같아야 하는 칸 (record는 검사 기록의 번호라 부를 때마다 다르다)
SAME_KEYS = ("verdict", "since", "base", "head", "paths", "summary", "tasks", "tests", "still_broken",
             "baseline_record")


class SinceBase(unittest.TestCase):
    """가짜 저장소와 도우미. 테스트는 아래 묶음들에 있다."""

    WORK = "w1"
    WORK_IGNORED = False  # 작업 폴더가 git 제외인 저장소인가

    def setUp(self):
        self.work = self.WORK
        self.work_dir = WORK_ROOT + "/" + self.work
        self.root = tempfile.mkdtemp(prefix="hb-test-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.write(".gitignore", "logs/\n__pycache__/\n.pytest_cache/\n" + (
            ".harness/artifacts/\n" if self.WORK_IGNORED else ""))
        self.write("conftest.py", "")
        self.app = BASE_APP
        self.write("app.py", self.app)
        self.write("tests/test_app.py", "from app import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n")
        self.write(".harness/docs/checks.json", json.dumps(CHECKS))
        self.write(self.work_dir + "/spec.md", "# 설명서\n\n- C1 빼기\n- C2 곱하기\n")
        self.write(self.work_dir + "/tasks.json",
                   json.dumps({"work": self.work, "tasks": [SUB, MUL]}, ensure_ascii=False))
        self.prepare()
        self.commit_all("start")

    def prepare(self):
        """첫 커밋에 더 넣을 것 (묶음마다 다르다)."""

    # --- 도우미 ---
    def git(self, *args):
        r = subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def head(self):
        return self.git("rev-parse", "HEAD").strip()

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def commit_all(self, msg):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)

    def commit_work(self, msg):
        """작업 폴더만 올려 커밋한다. 작업 이름의 글자가 글롭으로 읽히지 않게 경로를 글자 그대로 준다."""
        if not self.WORK_IGNORED:  # git 제외인 작업 폴더는 올릴 수 없다
            self.git("--literal-pathspecs", "add", self.work_dir)
        self.git("commit", "-q", "-m", msg)

    def last_json(self, r):
        try:
            return json.loads(r.stdout.strip().splitlines()[-1])
        except (IndexError, ValueError):
            self.fail("hb가 판정을 내지 않음: rc=%s out=%r err=%r" % (r.returncode, r.stdout[-300:], r.stderr[-300:]))

    def run_words(self, words):
        # 크기가 같은 변경이 같은 초에 쓰이면 옛 .pyc가 쓰여 깨진 동작이 가려지므로 바이트코드를 쓰지 않는다.
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run(words, cwd=self.root, capture_output=True, text=True, env=env)
        return r.returncode, self.last_json(r)

    def hb(self, *args):
        return self.run_words([sys.executable, HB, "--repo", self.root, *args])

    def ok(self, *args):
        rc, out = self.hb(*args)
        self.assertEqual((rc, out["verdict"]), (0, "ok"), out)
        return out

    def state(self):
        with open(os.path.join(self.root, self.work_dir, "state.json"), encoding="utf-8") as f:
            return json.load(f)

    def check_files(self):
        return sorted(os.listdir(os.path.join(self.root, self.work_dir, "checks")))

    def review_records(self):
        return [f for f in self.check_files() if "review" in f]

    def do_task(self, task, name, body):
        """할 일 하나를 개발 문서의 순서대로 끝낸다: 테스트와 빈 뼈대 → 실패 확인 → 구현 → 통과 확인 → 완료 → 커밋."""
        test = "tests/test_%s.py" % name
        self.write(test, "from app import %s\n\n\ndef test_%s():\n    %s\n" % (name, name, body))
        self.write("app.py", self.app + "\n\ndef %s(a, b):\n    return None\n" % name)
        self.ok("check", "--work", self.work, "--task", task["id"], "--phase", "red")
        self.app += "\n\ndef %s(a, b):\n    return a %s b\n" % (name, "-" if name == "sub" else "*")
        self.write("app.py", self.app)
        self.ok("check", "--work", self.work, "--task", task["id"], "--phase", "green")
        self.git("add", "app.py", test)
        self.ok("done", "--work", self.work, "--task", task["id"])
        self.commit_work("task " + task["id"])

    def finish_both(self):
        self.ok("baseline", "--work", self.work)
        self.do_task(SUB, "sub", "assert sub(5, 3) == 2")
        self.do_task(MUL, "mul", "assert mul(2, 3) == 6")

    def evaluate(self, number=1):
        """평가가 하는 일: 평가 대상 커밋 위에 작업 폴더(평가 기록과 진행표)만 커밋한다. 평가 대상 커밋을 돌려준다."""
        target = self.head()
        self.write("%s/eval-%02d.md" % (self.work_dir, number), "# 평가 %02d\n\n평가 대상 커밋: %s\n" % (number, target))
        self.write(self.work_dir + "/INDEX.md", "# 진행표\n\n평가 %02d: 검수로\n" % number)
        self.commit_work("평가 %02d 기록" % number)
        self.assertNotEqual(self.head(), target)  # 평가 기록 커밋이 그 위에 쌓였다
        self.assertEqual(self.git("rev-parse", "HEAD^").strip(), target)
        return target

    def review(self):
        """--since 없이 부른다."""
        return self.hb("review", "--work", self.work)

    def review_since(self, since):
        return self.hb("review", "--work", self.work, "--since=" + since)

    def assert_ok(self, rc, out):
        self.assertEqual((rc, out["verdict"]), (0, "ok"), out)

    def assert_stop(self, out, rc, words):
        self.assertNotEqual(rc, 0)
        self.assertEqual(out["verdict"], "stop", out)
        self.assertIn(words, out["reason"].replace("`", ""), out)

    def assert_stops_asking_for_since_without_running_checks(self):
        """C7: 멈추고, 이유가 --since를 달라는 것이고, 전체 검사를 돌리지 않았고, 검수 기록을 남기지 않았다."""
        before = (self.check_files(), self.state())
        rc, out = self.review()
        self.assert_stop(out, rc, NEEDS_SINCE)
        self.assertEqual(self.check_files(), before[0])
        self.assertEqual(self.state(), before[1])
        self.assertNotIn("record", out, out)


@unittest.skipUnless(importlib.util.find_spec("pytest"), "pytest가 깔린 파이썬으로 돌려야 함")
class ReviewWithoutSinceCase(SinceBase):
    # --- C6: 평가 기록 커밋에서 평가 대상 커밋을 정한다 ---
    def test_c6_without_since_gives_the_same_verdict_and_output_as_since_of_the_evaluated_commit(self):
        self.finish_both()
        target = self.evaluate()
        rc, given = self.review_since(target)
        self.assert_ok(rc, given)
        after_first = self.review_records()
        rc, omitted = self.review()
        self.assert_ok(rc, omitted)
        self.assertEqual(omitted["since"], target)  # 40자 커밋 ID 그대로다 (지금 커밋이 아니다)
        self.assertEqual(len(omitted["since"]), 40)
        self.assertNotEqual(omitted["since"], self.head())
        for key in SAME_KEYS:
            self.assertEqual(omitted[key], given[key], key)
        self.assertEqual(omitted["head"], self.head())
        self.assertEqual(omitted["paths"], ["app.py", "tests/test_mul.py", "tests/test_sub.py"])
        self.assertIn("평가 뒤 바뀐 것 없음", omitted["summary"])
        self.assertEqual(self.state()["review"]["since"], target)
        self.assertEqual(self.state()["review"]["record"], omitted["record"])
        self.assertGreater(len(self.review_records()), len(after_first))  # 생략했을 때도 전체 검사를 돌렸다

    def test_c6_records_committed_after_the_evaluation_do_not_move_the_evaluated_commit(self):
        """검수 기록과 진행표를 평가 기록 뒤에 커밋해도, 커밋하지 않은 다음 평가 기록이 있어도 평가 대상 커밋은 그대로다."""
        self.finish_both()
        target = self.evaluate()
        self.write(self.work_dir + "/review-01.md", "# 검수 01\n")
        self.write(self.work_dir + "/INDEX.md", "# 진행표\n\n검수 01\n")
        self.commit_work("검수 01 기록")
        self.write(self.work_dir + "/eval-02.md", "# 평가 02 (적는 중, 커밋 안 함)\n")
        rc, out = self.review()
        self.assert_ok(rc, out)
        self.assertEqual(out["since"], target)
        self.assertEqual(out["head"], self.head())

    def test_c6_after_a_second_evaluation_the_evaluated_commit_is_the_parent_of_the_last_eval_record_commit(self):
        self.finish_both()
        first = self.evaluate(1)
        self.app += "# 평가 01이 시킨 수정\n"
        self.write("app.py", self.app)
        self.commit_all("평가 뒤 수정")
        second = self.evaluate(2)
        self.assertNotEqual(first, second)
        rc, out = self.review()
        self.assert_ok(rc, out)
        self.assertEqual(out["since"], second)
        rc, given = self.review_since(second)
        self.assert_ok(rc, given)
        for key in SAME_KEYS:
            self.assertEqual(out[key], given[key], key)

    # --- C7: 평가 대상 커밋을 정할 수 없음 ---
    def test_c7_stops_asking_for_since_before_any_evaluation_and_runs_no_check(self):
        self.finish_both()
        self.assert_stops_asking_for_since_without_running_checks()
        self.assertNotIn("review", self.state())
        self.assertEqual(self.review_records(), [])
        rc, out = self.review_since(self.head())  # 값을 주면 지금처럼 된다
        self.assert_ok(rc, out)

    def test_c7_uncommitted_eval_record_is_not_used(self):
        self.finish_both()
        self.write(self.work_dir + "/eval-01.md", "# 평가 01 (커밋 안 함)\n")
        self.assert_stops_asking_for_since_without_running_checks()
        self.assertEqual(self.review_records(), [])

    def test_c7_eval_record_of_another_work_is_not_used(self):
        self.write(WORK_ROOT + "/w2/eval-01.md", "# 다른 작업의 평가 01\n")
        self.write("eval-01.md", "# 작업 폴더 밖의 같은 이름\n")
        self.commit_all("다른 작업의 평가 기록")
        self.finish_both()
        self.assert_stops_asking_for_since_without_running_checks()

    # --- C8: 평가 기록 커밋 뒤에 바뀐 것 ---
    def test_c8_stops_when_code_was_committed_after_the_eval_record_commit(self):
        self.finish_both()
        self.evaluate()
        self.write("app.py", self.app + "# 평가 뒤에 고침\n")
        self.commit_all("평가 뒤 수정")
        before = self.check_files()
        rc, out = self.review()
        self.assert_stop(out, rc, CHANGED_AFTER_EVAL)
        self.assertEqual(out["changed"], ["app.py"])
        self.assertEqual(self.check_files(), before)
        self.assertNotIn("review", self.state())

    def test_c8_stops_when_spec_was_committed_after_the_eval_record_commit(self):
        """설명서는 관리 기록이 아니다."""
        self.finish_both()
        self.evaluate()
        self.write(self.work_dir + "/spec.md", "# 설명서\n\n- C1 빼기\n- C2 곱하기\n- C3 나누기\n")
        self.commit_work("설명서 고침")
        rc, out = self.review()
        self.assert_stop(out, rc, CHANGED_AFTER_EVAL)
        self.assertEqual(out["changed"], [self.work_dir + "/spec.md"])
        self.assertEqual(self.review_records(), [])

    def test_c8_stops_when_the_eval_record_commit_itself_changed_code(self):
        """평가 기록 커밋이 코드도 함께 바꿨으면 그 부모가 평가 대상 커밋이고, 그 코드 변경은 평가 뒤에 바뀐 것이다."""
        self.finish_both()
        self.write(self.work_dir + "/eval-01.md", "# 평가 01\n")
        self.write("app.py", self.app + "# 평가 기록과 함께 커밋한 수정\n")
        self.commit_all("평가 기록과 코드를 함께")
        rc, out = self.review()
        self.assert_stop(out, rc, CHANGED_AFTER_EVAL)
        self.assertEqual(out["changed"], ["app.py"])
        self.assertEqual(self.review_records(), [])

    # --- C9: 목록이 낸 검수 명령을 그대로 돌린다 ---
    def test_c9_review_command_listed_by_needs_has_no_since_and_runs_as_listed(self):
        self.finish_both()
        target = self.evaluate()
        listed = self.ok("needs", "--work", self.work, "--stage", "review")
        commands = [e["target"] for e in listed["entries"] if e["kind"] == "run"
                    and any(os.path.basename(word) == "hb.py" for word in e["target"])]
        self.assertEqual(len(commands), 1, listed["entries"])
        command = commands[0]
        self.assertEqual(command[-3:], ["review", "--work", self.work], command)
        self.assertEqual([word for word in command if word.startswith("--since")], [], command)
        rc, out = self.run_words(command)  # 값을 끼워 넣지 않고 목록의 글자 그대로 돌린다
        self.assert_ok(rc, out)
        self.assertEqual(out["since"], target)


@unittest.skipUnless(importlib.util.find_spec("pytest"), "pytest가 깔린 파이썬으로 돌려야 함")
class IgnoredWorkFolderCase(SinceBase):
    """C7: 작업 폴더가 git 제외인 저장소. 평가 기록이 커밋되지 않으므로 평가 대상 커밋을 정할 수 없다."""

    WORK_IGNORED = True

    def test_c7_stops_asking_for_since_when_the_work_folder_is_git_ignored(self):
        self.finish_both()
        self.write(self.work_dir + "/eval-01.md", "# 평가 01\n")
        self.assertEqual(self.git("ls-files", "--", ".harness/artifacts"), "")  # 작업 폴더는 커밋에 없다
        rc, out = self.review_since(self.head())  # 값을 주면 지금처럼 된다
        self.assert_ok(rc, out)
        self.assert_stops_asking_for_since_without_running_checks()


@unittest.skipUnless(importlib.util.find_spec("pytest"), "pytest가 깔린 파이썬으로 돌려야 함")
class RootEvalRecordCase(SinceBase):
    """C7: 평가 기록을 마지막으로 바꾼 커밋이 저장소의 첫 커밋이라 부모가 없다."""

    def prepare(self):
        self.write(self.work_dir + "/eval-01.md", "# 평가 01 (첫 커밋에 든 것)\n")

    def test_c7_stops_asking_for_since_when_the_eval_record_commit_has_no_parent(self):
        self.finish_both()
        self.assertEqual(self.git("log", "--format=%P", "--", self.work_dir + "/eval-01.md").strip(), "")
        rc, out = self.review_since(self.head())  # 값을 주면 지금처럼 된다
        self.assert_ok(rc, out)
        self.assert_stops_asking_for_since_without_running_checks()


@unittest.skipUnless(importlib.util.find_spec("pytest"), "pytest가 깔린 파이썬으로 돌려야 함")
class GlobWorkNameCase(SinceBase):
    """작업 이름의 글자가 글롭으로 읽히면 다른 작업(w1, w2)의 평가 기록이 이 작업의 것으로 잡힌다."""

    WORK = "w[12]"

    def test_c7_work_name_is_not_read_as_a_glob_when_looking_for_eval_records(self):
        self.write(WORK_ROOT + "/w1/eval-01.md", "# w1의 평가 01\n")
        self.write(WORK_ROOT + "/w2/eval-01.md", "# w2의 평가 01\n")
        self.commit_all("다른 작업들의 평가 기록")
        self.finish_both()
        rc, out = self.review_since(self.head())  # 값을 주면 지금처럼 된다
        self.assert_ok(rc, out)
        self.assert_stops_asking_for_since_without_running_checks()

    def test_c6_work_name_with_glob_letters_finds_its_own_eval_record(self):
        self.finish_both()
        target = self.evaluate()
        rc, out = self.review()
        self.assert_ok(rc, out)
        self.assertEqual(out["since"], target)


if __name__ == "__main__":
    unittest.main()
