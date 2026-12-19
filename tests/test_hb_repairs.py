"""원래 깨진 테스트를 고치는 할 일(tasks.json의 repairs)의 테스트.

test_hb.py처럼 임시 git 저장소에 작은 가짜 제품을 만들고, 진짜 hb.py와 진짜 pytest로 검사를 돌린다.
가짜 제품에는 바탕 검사에서 원래 깨져 있는 테스트가 둘 있다. 하나(test_half)는 제품의 버그라 고칠 수 있고,
하나(test_plain_broken)는 끝까지 깨진 채로 둔다(고르지 않은 것이 그대로인지 보려고).
실행: <테스트 환경의 python> -m pytest tests/test_hb_repairs.py   (pytest가 깔린 파이썬이어야 함)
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
WORK = "w1"
WORK_DIR = ".harness/artifacts/work/" + WORK

CHECKS = {
    "version": 1,
    "runner": "pytest",
    "full_args": ["-q"],
    "timeout_seconds": 120,
    "test_globs": ["test_*.py", "conftest.py"],
}
HALF = "tests.test_old::test_half"
PLAIN = "tests.test_old::test_plain_broken"
ADD = "tests.test_app::test_add"
SUB = "tests.test_new::test_sub"

REPAIR = {
    "id": "01", "title": "반으로 나누기 버그", "kind": "bug", "criteria": ["C1"],
    "allowed_files": ["app.py", "tests/test_old.py"], "check_args": ["tests/test_old.py"],
    "repairs": [HALF],
}
FEATURE = {
    "id": "02", "title": "빼기", "kind": "feature", "criteria": ["C2"],
    "allowed_files": ["app.py", "tests/test_new.py"], "check_args": ["tests/test_new.py"],
}
NO_FAILURE = "실패한 테스트가 없음"

ADD_FN = "def add(a, b):\n    return a + b\n"
HALF_BROKEN = "\n\ndef half(n):\n    return n\n"
HALF_FIXED = "\n\ndef half(n):\n    return n // 2\n"
SUB_STUB = "\n\ndef sub(a, b):\n    return None\n"
SUB_DONE = "\n\ndef sub(a, b):\n    return a - b\n"

PLAIN_TEST = "\n\ndef test_plain_broken():\n    assert 1 == 2\n"
OLD_TEST = "from app import half\n\n\ndef test_half():\n    assert half(4) == 2\n" + PLAIN_TEST
OLD_TEST_SKIPPED = ("import pytest\n\n\n@pytest.mark.skip(reason='나중에')\ndef test_half():\n    assert False\n"
                    + PLAIN_TEST)
OLD_TEST_SETUP_ERROR = ("import pytest\nfrom app import half\n\n\n@pytest.fixture\ndef boom():\n"
                        "    raise RuntimeError('준비 실패')\n\n\ndef test_half(boom):\n    assert half(4) == 2\n"
                        + PLAIN_TEST)
OLD_TEST_IMPORT_ERROR = "def test_half():\n    from app import no_such_name\n    assert no_such_name\n" + PLAIN_TEST
NEW_TEST = "from app import sub\n\n\ndef test_sub():\n    assert sub(5, 3) == 2\n"


@unittest.skipUnless(importlib.util.find_spec("pytest"), "pytest가 깔린 파이썬으로 돌려야 함")
class RepairsCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="hb-test-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.write(".gitignore", "logs/\n__pycache__/\n.pytest_cache/\n")
        self.write("conftest.py", "")
        self.write("app.py", ADD_FN + HALF_BROKEN)
        self.write("tests/test_app.py", "from app import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n")
        self.write("tests/test_old.py", OLD_TEST)
        self.write(".harness/docs/checks.json", json.dumps(CHECKS))
        self.write_tasks(REPAIR)
        self.commit_all("start")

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

    def write_tasks(self, *tasks):
        self.write(WORK_DIR + "/tasks.json", json.dumps({"work": WORK, "tasks": list(tasks)}, ensure_ascii=False))

    def commit_all(self, msg):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)

    def commit_work(self, msg):
        self.git("add", WORK_DIR)
        self.git("commit", "-q", "-m", msg)

    def hb(self, *args):
        # 크기가 같은 변경이 같은 초에 쓰이면 옛 .pyc가 쓰여 깨진 동작이 가려지므로 바이트코드를 쓰지 않는다.
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, HB, "--repo", self.root, *args], capture_output=True, text=True, env=env)
        try:
            out = json.loads(r.stdout.strip().splitlines()[-1])
        except (IndexError, ValueError):
            self.fail("hb가 판정을 내지 않음: rc=%s out=%r err=%r" % (r.returncode, r.stdout[-300:], r.stderr[-300:]))
        return r.returncode, out

    def ok(self, *args):
        rc, out = self.hb(*args)
        self.assertEqual((rc, out["verdict"]), (0, "ok"), out)
        return out

    def stopped(self, *args):
        rc, out = self.hb(*args)
        self.assertEqual(out["verdict"], "stop", out)
        self.assertNotEqual(rc, 0, out)
        return out

    def red(self, task_id="01"):
        return ("check", "--work", WORK, "--task", task_id, "--phase", "red")

    def green(self, task_id="01"):
        return ("check", "--work", WORK, "--task", task_id, "--phase", "green")

    def review(self):
        return ("review", "--work", WORK, "--since=" + self.head())

    def state(self):
        with open(os.path.join(self.root, WORK_DIR, "state.json"), encoding="utf-8") as f:
            return json.load(f)

    def check_records(self):
        return sorted(os.listdir(os.path.join(self.root, WORK_DIR, "checks")))

    def baseline(self):
        """바탕 검사. 원래 깨져 있던 것은 고칠 것(HALF)과 그대로 둘 것(PLAIN) 둘이다."""
        out = self.ok("baseline", "--work", WORK)
        self.assertEqual(out["broken"], [HALF, PLAIN])

    def finish_repair(self):
        """고치는 할 일 01을 개발 문서의 순서대로 끝낸다: 실패 확인(새 테스트 없음) → 고침 → 통과 확인 → 완료 → 커밋."""
        self.ok(*self.red())
        self.write("app.py", ADD_FN + HALF_FIXED)
        self.ok(*self.green())
        self.git("add", "app.py")
        self.ok("done", "--work", WORK, "--task", "01")
        self.commit_work("task 01")

    def assert_wrong_repairs(self, out, before, records):
        """repairs가 틀려 멈춘 뒤: 실패 확인 기록이 남지 않고 state.json이 그대로다."""
        self.assertNotIn(NO_FAILURE, out["reason"])
        self.assertEqual(self.state(), before)
        if records is not None:  # 테스트를 돌리기 전에 멈추는 경우(a, b, c)는 검사 기록도 늘지 않는다
            self.assertEqual(self.check_records(), records)

    # --- C1: repairs에 적은 원래 깨진 테스트는 이 할 일의 실패로 친다 ---
    def test_red_accepts_listed_baseline_broken_test_without_any_new_test(self):
        self.baseline()
        rc, out = self.hb(*self.red())
        self.assertEqual((rc, out["verdict"]), (0, "ok"), out)
        self.assertEqual(out["failed"], [HALF])  # 적지 않은 원래 깨진 테스트(PLAIN)는 지금처럼 치지 않는다
        red = self.state()["tasks"]["01"]["red"]
        self.assertEqual(red["failed"], [HALF])
        self.assertEqual(red.get("repairs"), [HALF])

    def test_red_counts_new_failing_test_together_with_listed_one(self):
        self.write_tasks(dict(REPAIR, check_args=["tests/test_old.py", "tests/test_new.py"]))
        self.baseline()
        self.write("tests/test_new.py", NEW_TEST)
        self.write("app.py", ADD_FN + HALF_BROKEN + SUB_STUB)
        out = self.ok(*self.red())
        self.assertEqual(out["failed"], [SUB, HALF])
        self.assertEqual(self.state()["tasks"]["01"]["red"].get("repairs"), [HALF])

    def test_red_record_keeps_repairs_sorted_once_and_retake_uses_current_tasks_json(self):
        self.write_tasks(dict(REPAIR, repairs=[PLAIN, HALF, HALF]))  # 같은 이름이 두 번이면 한 번으로 본다
        self.baseline()
        out = self.ok(*self.red())
        self.assertEqual(out["failed"], [HALF, PLAIN])
        self.assertEqual(self.state()["tasks"]["01"]["red"].get("repairs"), [HALF, PLAIN])
        self.write_tasks(REPAIR)  # 실패 확인을 다시 받으면 그때의 tasks.json 값이 남는다
        out = self.ok(*self.red())
        self.assertEqual(out["failed"], [HALF])
        entry = self.state()["tasks"]["01"]
        self.assertEqual(entry["red"].get("repairs"), [HALF])
        self.assertEqual([r.get("repairs") for r in entry["red_history"]], [[HALF, PLAIN]])

    # --- C2: repairs가 없으면 지금과 같고, 멈출 때 실패한 원래 깨진 테스트의 이름을 낸다 ---
    def test_without_repairs_red_stops_and_names_known_failed_tests(self):
        plain = {k: v for k, v in REPAIR.items() if k != "repairs"}
        self.write_tasks(plain)
        self.baseline()
        before = self.state()
        out = self.stopped(*self.red())
        self.assertIn(NO_FAILURE, out["reason"])
        self.assertEqual(out.get("known_failed"), [HALF, PLAIN])
        self.assertNotIn("failed", out)
        self.assertEqual(self.state(), before)

    def test_known_failed_names_only_selected_tests_that_failed(self):
        plain = {k: v for k, v in REPAIR.items() if k != "repairs"}
        self.write_tasks(dict(plain, check_args=["tests/test_app.py"]))  # 원래 깨진 테스트를 고르지 않음
        self.baseline()
        out = self.stopped(*self.red())
        self.assertIn(NO_FAILURE, out["reason"])
        self.assertNotIn("known_failed", out)
        self.write_tasks(dict(plain, check_args=["tests/test_old.py::test_half", "tests/test_app.py"]))
        out = self.stopped(*self.red())
        self.assertIn(NO_FAILURE, out["reason"])
        self.assertEqual(out.get("known_failed"), [HALF])  # 고르지 않은 PLAIN은 나오지 않는다

    def test_empty_repairs_is_the_same_as_none(self):
        self.write_tasks(dict(REPAIR, kind="feature", repairs=[]))  # 빈 목록이면 kind도 따지지 않는다
        self.baseline()
        before = self.state()
        out = self.stopped(*self.red())
        self.assertIn(NO_FAILURE, out["reason"])
        self.assertEqual(out.get("known_failed"), [HALF, PLAIN])
        self.assertEqual(self.state(), before)

    def test_red_record_has_no_repairs_field_when_task_has_none(self):
        self.write_tasks(dict(FEATURE, id="01", repairs=[]))
        self.baseline()
        self.write("tests/test_new.py", NEW_TEST)
        self.write("app.py", ADD_FN + HALF_BROKEN + SUB_STUB)
        out = self.ok(*self.red())
        self.assertEqual(out["failed"], [SUB])
        self.assertNotIn("known_failed", out)
        self.assertNotIn("repairs", self.state()["tasks"]["01"]["red"])
        self.write("app.py", ADD_FN + HALF_BROKEN + SUB_DONE)
        out = self.ok(*self.green())
        self.assertIn("원래 깨져 있던 것 2건", out["summary"])  # 고친 것이 없으면 둘 다 그대로 센다

    # --- C3: repairs가 틀리면 테스트 결과와 상관없이 멈추고 실패 확인 기록을 남기지 않는다 ---
    def _with_new_failing_test(self, *tasks):
        """repairs가 맞았다면 실패 확인이 됐을 상황: 본문에서 실패하는 새 테스트가 함께 있다."""
        self.write_tasks(*tasks)
        self.baseline()
        self.write("tests/test_new.py", NEW_TEST)
        self.write("app.py", ADD_FN + HALF_BROKEN + SUB_STUB)
        return self.state(), self.check_records()

    def test_c3a_repairs_that_is_not_a_list_of_nonempty_strings_stops_before_running(self):
        task = dict(REPAIR, check_args=["tests/test_old.py", "tests/test_new.py"])
        before, records = self._with_new_failing_test(task)
        for bad in (HALF, [HALF, 1], [HALF, ""], {HALF: True}, [[HALF]]):
            with self.subTest(repairs=bad):
                self.write_tasks(dict(task, repairs=bad))
                out = self.stopped(*self.red())
                self.assert_wrong_repairs(out, before, records)

    def test_c3b_repairs_on_a_task_that_is_not_a_bug_stops_before_running(self):
        task = dict(REPAIR, kind="feature", check_args=["tests/test_old.py", "tests/test_new.py"])
        before, records = self._with_new_failing_test(task)
        out = self.stopped(*self.red())
        self.assertIn("bug", out["reason"])
        self.assertIn(HALF, out.get("tests", []))
        self.assert_wrong_repairs(out, before, records)

    def test_c3c_name_that_was_not_broken_at_baseline_stops_before_running(self):
        missing = "tests.test_old::test_no_such_test"
        task = dict(REPAIR, check_args=["tests/test_old.py", "tests/test_new.py"], repairs=[HALF, ADD, missing])
        before, records = self._with_new_failing_test(task)
        out = self.stopped(*self.red())
        self.assertEqual(out.get("tests"), [ADD, missing])  # 바탕 검사에서 깨져 있던 HALF는 나오지 않는다
        self.assert_wrong_repairs(out, before, records)

    def test_c3d_listed_test_that_was_not_selected_stops(self):
        task = dict(REPAIR, check_args=["tests/test_new.py"])
        before, _ = self._with_new_failing_test(task)
        out = self.stopped(*self.red())
        self.assertEqual(out.get("tests"), [HALF])
        self.assert_wrong_repairs(out, before, None)

    def test_c3d_listed_test_that_already_passes_stops(self):
        task = dict(REPAIR, check_args=["tests/test_old.py", "tests/test_new.py"], repairs=[HALF, PLAIN])
        before, _ = self._with_new_failing_test(task)
        self.write("app.py", ADD_FN + HALF_FIXED + SUB_STUB)  # 이미 고쳐져 있음(다른 할 일이 먼저 고친 경우도 같다)
        out = self.stopped(*self.red())
        self.assertEqual(out.get("tests"), [HALF])  # 본문에서 실패한 PLAIN은 나오지 않는다
        self.assert_wrong_repairs(out, before, None)

    def test_c3d_listed_test_that_is_skipped_stops(self):
        task = dict(REPAIR, check_args=["tests/test_old.py", "tests/test_new.py"])
        before, _ = self._with_new_failing_test(task)
        self.write("tests/test_old.py", OLD_TEST_SKIPPED)
        out = self.stopped(*self.red())
        self.assertEqual(out.get("tests"), [HALF])
        self.assert_wrong_repairs(out, before, None)

    def test_c3d_listed_test_that_errors_in_setup_stops(self):
        task = dict(REPAIR, check_args=["tests/test_old.py", "tests/test_new.py"])
        before, _ = self._with_new_failing_test(task)
        self.write("tests/test_old.py", OLD_TEST_SETUP_ERROR)
        out = self.stopped(*self.red())
        self.assertEqual(out.get("tests"), [HALF])
        self.assert_wrong_repairs(out, before, None)

    def test_c3d_listed_test_that_fails_on_import_stops(self):
        task = dict(REPAIR, check_args=["tests/test_old.py", "tests/test_new.py"])
        before, _ = self._with_new_failing_test(task)
        self.write("tests/test_old.py", OLD_TEST_IMPORT_ERROR)
        out = self.stopped(*self.red())
        self.assertEqual(out.get("tests"), [HALF])
        self.assert_wrong_repairs(out, before, None)

    def test_c3_each_kind_of_wrong_repairs_has_its_own_reason(self):
        self.baseline()
        before = self.state()
        cases = {
            "a": dict(REPAIR, repairs=[HALF, ""]),
            "b": dict(REPAIR, kind="feature"),
            "c": dict(REPAIR, repairs=[ADD]),
            "d": dict(REPAIR, check_args=["tests/test_app.py"]),
        }
        reasons = {}
        for name, task in cases.items():
            self.write_tasks(task)
            reasons[name] = self.stopped(*self.red())["reason"]
        self.assertEqual(len(set(reasons.values())), 4, reasons)
        for name, reason in reasons.items():
            self.assertNotIn(NO_FAILURE, reason, name)
        self.assertEqual(self.state(), before)

    # --- C4: 통과 확인. 고친 테스트는 "원래 깨져 있던 것"에서 빠진다 ---
    def test_green_stops_while_repaired_test_still_fails(self):
        self.baseline()
        self.ok(*self.red())
        self.write("app.py", ADD_FN + "\n\ndef half(n):\n    return n - 1\n")  # 고쳤다지만 아직 틀림
        out = self.stopped(*self.green())
        self.assertIn("아직 통과하지 않음", out["reason"])
        self.assertEqual(out.get("tests"), [HALF])
        self.assertNotIn("green", self.state()["tasks"]["01"])

    def test_green_summary_counts_baseline_broken_without_the_repaired_one(self):
        self.baseline()
        self.ok(*self.red())
        self.write("app.py", ADD_FN + HALF_FIXED)
        out = self.ok(*self.green())
        self.assertIn("새로 깨진 것 없음", out["summary"])
        self.assertIn("원래 깨져 있던 것 1건", out["summary"])  # 2건(HALF, PLAIN)에서 고친 HALF를 뺀 수

    def test_later_task_green_counts_without_the_repair_of_a_done_task(self):
        self.write_tasks(REPAIR, FEATURE)
        self.baseline()
        self.finish_repair()
        self.write("tests/test_new.py", NEW_TEST)
        self.write("app.py", ADD_FN + HALF_FIXED + SUB_STUB)
        out = self.ok(*self.red("02"))
        self.assertEqual(out["failed"], [SUB])
        self.write("app.py", ADD_FN + HALF_FIXED + SUB_DONE)
        out = self.ok(*self.green("02"))
        self.assertIn("원래 깨져 있던 것 1건", out["summary"])

    def test_later_task_green_stops_when_repaired_test_breaks_again(self):
        self.write_tasks(REPAIR, FEATURE)
        self.baseline()
        self.finish_repair()
        self.write("tests/test_new.py", NEW_TEST)
        self.write("app.py", ADD_FN + HALF_FIXED + SUB_STUB)
        self.ok(*self.red("02"))
        self.write("app.py", ADD_FN + HALF_BROKEN + SUB_DONE)  # 02를 구현하다가 01이 고친 것을 되돌림
        out = self.stopped(*self.green("02"))
        self.assertIn("새로 깨진 테스트가 있음", out["reason"])
        self.assertEqual(out.get("new_broken"), [HALF])  # 고치지 않은 PLAIN은 새로 깨진 것이 아니다
        self.assertNotIn("green", self.state()["tasks"]["02"])

    # --- C5: 검수 검사 ---
    def test_review_lists_repaired_test_as_the_tasks_test_not_as_still_broken(self):
        self.baseline()
        self.finish_repair()
        rc, out = self.hb(*self.review())
        self.assertEqual((rc, out["verdict"]), (0, "ok"), out)
        self.assertEqual(out["tasks"], {"01": {"criteria": ["C1"], "tests": [HALF]}})
        self.assertEqual(out["still_broken"], [PLAIN])
        self.assertIn("원래 깨져 있던 것 1건", out["summary"])
        self.assertIn("새로 깨진 것 없음", out["summary"])

    def test_review_stops_when_repaired_test_is_broken_again_in_the_final_run(self):
        self.baseline()
        self.finish_repair()
        self.write("app.py", ADD_FN + HALF_BROKEN)
        self.commit_all("허락된 파일이지만 고친 것을 되돌림")
        out = self.stopped(*self.review())
        # 고친 테스트는 "원래 깨져 있던 것"에서 빠졌으므로 다시 깨지면 새로 깨진 것이다(할 일의 테스트 판정보다 앞).
        self.assertIn("새로 깨진 테스트가 있음", out["reason"])
        self.assertEqual(out.get("new_broken"), [HALF])  # 고치지 않은 PLAIN은 새로 깨진 것이 아니다
        self.assertNotIn("review", self.state())

    def test_review_stops_when_repaired_test_is_skipped_in_the_final_run(self):
        self.baseline()
        self.finish_repair()
        self.write("tests/test_old.py", OLD_TEST_SKIPPED)
        self.commit_all("고친 테스트를 건너뛰게 바꿈")
        out = self.stopped(*self.review())
        self.assertIn("할 일의 테스트", out["reason"])
        self.assertEqual(out.get("tests"), {"01": [HALF]})
        self.assertNotIn("review", self.state())


if __name__ == "__main__":
    unittest.main()
