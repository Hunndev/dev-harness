"""hb needs 명령의 테스트: 명령의 틀과 계획·평가·검수 단계의 목록, 그리고 --task 없이 부른 개발 단계.

상황마다 임시 git 저장소에 작은 가짜 제품과 작업 폴더를 만들고, 실제 hb.py를 subprocess로 부른다.
needs는 검사를 돌리지 않으므로 pytest가 깔리지 않은 파이썬에서도 돈다.
개발 단계의 --task와 검사 계약의 aux(할 일 02), --format claude와 --granted(할 일 03)는 여기서 보지 않는다.

항목 하나의 칸 이름과 값(설명서가 글자를 정하지 않은 것은 이 테스트가 정했다):
  who     누가. conductor, implementer, reviewer (설명서의 글자)
  kind    종류. write(쓰기), run(실행), agent(보조 AI 부르기), skill(스킬 부르기)
  target  대상. write면 저장소 기준 경로(문자열), run이면 명령의 문자열 목록
  why     까닭 한 줄
실행: <python> -m pytest tests/test_hb_needs.py -rA
"""
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HB = os.environ.get("HB_PATH") or os.path.join(HERE, "..", "bin", "hb.py")
WORK_ROOT = ".harness/artifacts/work"
WORK = "w1"
WORK_DIR = WORK_ROOT + "/" + WORK
NEW_WORK = "brand-new-7"
NEW_WORK_DIR = WORK_ROOT + "/" + NEW_WORK

CHECKS = {
    "version": 1,
    "runner": "pytest",
    "full_args": ["-q"],
    "timeout_seconds": 120,
    "test_globs": ["test_*.py", "conftest.py"],
}
TASK = {
    "id": "01",
    "title": "빼기 기능",
    "kind": "feature",
    "criteria": ["C1"],
    "allowed_files": ["app.py", "tests/test_new.py"],
    "check_args": ["tests/test_new.py"],
}
JEST_COMMAND = "run-product-tests-4417"

WHO = ("conductor", "implementer", "reviewer")
KINDS = ("write", "run", "agent", "skill")
ENTRY_KEYS = ("who", "kind", "target", "why")
STAGES = ("plan", "dev", "eval", "review")

HB_COMMANDS = ("preflight", "baseline", "check", "done", "setup-fix", "review", "needs", "changes")
# 저장소를 바꾸지 않는 git 명령
GIT_READ = ("status", "rev-parse", "diff", "log", "show", "ls-files", "ls-tree", "cat-file", "blame", "grep",
            "check-ignore", "merge-base", "rev-list", "describe", "shortlog")
FORBIDDEN_WORDS = ("push", "merge", "pull", "rebase", "cherry-pick")
# 명령을 잇거나 출력을 돌리는 낱말. 이것이 든 명령은 명령 하나가 아니다 (검토 앞뒤 세 명령, 변경 기록 뜨기는 할 일 02의 것)
SHELL_WORDS = ("|", "||", "&&", ";", "&", ">", ">>", "<")
MISSING_WORK = "작업 폴더가 없음"


def inside(path, folder):
    """path가 저장소 기준 상대 경로이고 folder 자신이거나 그 아래인가."""
    if not isinstance(path, str) or not path or os.path.isabs(path):
        return False
    norm = posixpath.normpath(path)
    return norm == folder or norm.startswith(folder + "/")


def write_label(target, work_dir):
    """쓰기 대상이 작업 폴더의 어느 파일인지. 작업 폴더 밖이면 outside, 정해지지 않은 파일이면 other."""
    if not inside(target, work_dir):
        return "outside:%s" % (target,)
    rel = posixpath.normpath(target)[len(work_dir) + 1:]
    if rel in ("spec.md", "INDEX.md", "tasks.json"):
        return rel
    if rel == "tasks" or rel.startswith("tasks/"):
        return "tasks/"
    if re.fullmatch(r"eval-[^/]+\.md", rel):
        return "eval-NN.md"
    if re.fullmatch(r"review-[^/]+\.md", rel):
        return "review-NN.md"
    return "other:" + rel


def hb_command(target):
    """명령이 hb.py를 부르는 것이면 그 하위 명령 이름. 아니면 None."""
    for i, word in enumerate(target):
        if os.path.basename(word) == "hb.py":
            for later in target[i + 1:]:
                if later in HB_COMMANDS:
                    return later
            return "?"
    return None


def option(target, name):
    """명령에서 name 바로 뒤의 값. 없으면 None."""
    if name in target and target.index(name) + 1 < len(target):
        return target[target.index(name) + 1]
    return None


def deploy_checked_words(target):
    """배포 낱말을 찾을 낱말들.

    hb.py를 부르는 명령은 하위 명령 이름과 옵션 이름만 본다. 파이썬 경로, hb.py 경로, 옵션의 값(--repo의 경로 등)은
    구현이 정하는 것이 아니라 돌리는 환경의 것이라 보지 않는다. 그 밖의 명령은 모든 낱말을 본다.
    """
    for i, word in enumerate(target):
        if os.path.basename(word) == "hb.py":
            rest = target[i + 1:]
            words = []
            for j, later in enumerate(rest):
                if later.startswith("-"):
                    words.append(later.split("=", 1)[0])  # --repo=<경로> 꼴이면 옵션 이름만
                elif j == 0 or not rest[j - 1].startswith("-"):
                    words.append(later)
            return words
    return list(target)


def run_label(target, work_dir):
    """실행 대상을 종류 이름으로 바꾼다. 어느 종류도 아니면 명령 전체를 붙여 other로 낸다."""
    other = "other:" + " ".join(target)
    if [w for w in target if w in SHELL_WORDS]:  # 파이프, 리디렉션, 이어 붙인 명령은 읽기용 git도 하네스 명령도 아니다
        return other
    sub = hb_command(target)
    if sub is not None:
        return "hb:" + sub
    if target[0] != "git" or len(target) < 2:
        return other
    name, rest = target[1], target[2:]
    if name in GIT_READ:
        return "git-read"
    if name == "branch":
        if not rest or rest == ["--show-current"]:
            return "git-read"
        return "git-branch" if all(not a.startswith("-") for a in rest) else other
    if name == "switch" and ("-c" in rest or "--create" in rest):
        return "git-branch"
    if name == "checkout" and "-b" in rest:
        return "git-branch"
    if name == "add":  # 경로를 하나하나 지정해야 하고 모두 작업 폴더 안이어야 한다 (-A, ., -f 는 여기서 걸러진다)
        return "git-add-work" if rest and all(inside(p, work_dir) for p in rest) else other
    if name == "commit":
        return other if {"-a", "--all", "-am"} & set(rest) else "git-commit"
    return other


class NeedsCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="hb-needs-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.write(".gitignore", "logs/\n__pycache__/\n.pytest_cache/\n")
        self.write("conftest.py", "")
        self.write("app.py", "def add(a, b):\n    return a + b\n")
        self.write("tests/test_app.py", "from app import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n")
        self.write(".harness/docs/checks.json", json.dumps(CHECKS))
        self.write(WORK_DIR + "/tasks.json", json.dumps({"work": WORK, "tasks": [TASK]}, ensure_ascii=False))
        self.write(WORK_DIR + "/spec.md", "# 설명서\n\n상태: 확정\n")
        self.write(WORK_DIR + "/INDEX.md", "# 진행표\n\n상태: 확정\n")
        self.write(WORK_DIR + "/tasks/01-sub.md", "# 01 빼기 기능\n")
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

    def hb(self, *args):
        """hb.py를 돌려 (종료 코드, 출력 마지막 줄의 JSON)을 낸다. 마지막 줄이 JSON 한 줄이 아니면 실패다."""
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
        if entry["kind"] == "write":
            self.assertIsInstance(target, str, entry)
            self.assertTrue(target.strip(), entry)
        elif entry["kind"] == "run":
            self.assertIsInstance(target, list, entry)
            self.assertTrue(target, entry)
            for word in target:
                self.assertIsInstance(word, str, entry)
                self.assertTrue(word, entry)
        else:
            self.assertTrue(target, entry)
        self.assertIsInstance(entry["why"], str, entry)
        self.assertTrue(entry["why"].strip(), entry)
        self.assertNotIn("\n", entry["why"].strip(), entry)

    def entries(self, stage, *args, work=WORK):
        """ok로 낸 목록. 항목의 모양까지 확인해서 돌려준다."""
        rc, out = self.needs(stage, *args, work=work)
        self.assertEqual((rc, out.get("verdict")), (0, "ok"), out)
        self.assertIsInstance(out.get("entries"), list, out)
        self.assertTrue(out["entries"], out)
        for entry in out["entries"]:
            self.assertEntryShape(entry)
        return out["entries"]

    def write_targets(self, entries):
        return [e["target"] for e in entries if e["kind"] == "write"]

    def run_targets(self, entries):
        return [e["target"] for e in entries if e["kind"] == "run"]

    def write_labels(self, entries, work_dir=WORK_DIR):
        return {write_label(t, work_dir) for t in self.write_targets(entries)}

    def run_labels(self, entries, work_dir=WORK_DIR):
        return {run_label(t, work_dir) for t in self.run_targets(entries)}

    def hb_runs(self, entries, sub):
        return [t for t in self.run_targets(entries) if hb_command(t) == sub]

    def assertStop(self, rc, out):
        self.assertNotEqual(rc, 0, out)
        self.assertEqual(out.get("verdict"), "stop", out)
        self.assertIsInstance(out.get("reason"), str, out)
        self.assertTrue(out["reason"].strip(), out)
        self.assertFalse(out.get("entries"), out)  # 멈출 때는 쓸 수 있는 목록을 내지 않는다

    def assertOnlyConductorWithoutAgents(self, entries):
        """이 단계들은 세션 하나(지휘)가 하고 보조 AI를 부르지 않는다."""
        for entry in entries:
            self.assertEqual(entry["who"], "conductor", entry)
            self.assertNotEqual(entry["kind"], "agent", entry)

    def assertPlanList(self, entries, work, work_dir):
        targets = self.write_targets(entries)
        for name in ("spec.md", "INDEX.md", "tasks.json"):
            self.assertIn(work_dir + "/" + name, targets, entries)
        labels = self.write_labels(entries, work_dir)
        self.assertIn("tasks/", labels, entries)
        self.assertEqual(labels, {"spec.md", "INDEX.md", "tasks.json", "tasks/"}, entries)
        runs = self.run_labels(entries, work_dir)
        for needed in ("git-branch", "git-add-work", "git-commit", "hb:preflight"):
            self.assertIn(needed, runs, entries)
        self.assertLessEqual(runs, {"git-branch", "git-add-work", "git-commit", "hb:preflight", "git-read"}, entries)
        for target in self.hb_runs(entries, "preflight"):
            self.assertEqual(option(target, "--work"), work, target)
            self.assertNotIn("--task", target, target)
        self.assertOnlyConductorWithoutAgents(entries)

    def remove_work_folders(self):
        shutil.rmtree(os.path.join(self.root, ".harness", "artifacts"))
        self.commit("작업 폴더 없음")
        self.assertFalse(os.path.exists(os.path.join(self.root, WORK_DIR)))

    def use_jest_contract(self):
        self.write(".harness/docs/checks.json", json.dumps({
            "version": 1, "runner": "jest", "command": [JEST_COMMAND, "--ci"], "full_args": [],
            "timeout_seconds": 60, "test_globs": ["*.test.txt"]}))
        self.commit("jest 계약")

    def fake_records(self):
        """프로그램이 남기는 기록의 자리에 파일을 둔다. needs는 이 기록에 기대지 않으므로 내용은 모양만 맞춘다."""
        head = self.git("rev-parse", "HEAD").strip()
        self.write(WORK_DIR + "/state.json", json.dumps({
            "version": 1, "work": WORK, "tool": "claude-code", "tasks": {},
            "baseline": {"head": head, "branch": "main", "broken": [], "total": 1,
                         "record": "checks/001-baseline.json", "at": "2026-01-01T00:00:00Z"}}))
        self.write(WORK_DIR + "/checks/001-baseline.json", json.dumps({"total": 1, "seconds": 1}))
        self.write(WORK_DIR + "/logs/001-baseline.log", "1 passed\n")
        self.write(WORK_DIR + "/eval-01.md", "# 평가 01\n\n다음 단계: 검수로\n")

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

    def record_paths(self, work_dir=WORK_DIR):
        return [name for name in ("state.json", "checks", "logs")
                if os.path.exists(os.path.join(self.root, work_dir, name))]

    # --- C1: 출력의 모양 ---
    def test_c1_last_line_is_json_with_verdict_stage_entries_summary_for_every_stage(self):
        for stage in STAGES:
            rc, out = self.needs(stage)
            self.assertEqual((rc, out.get("verdict")), (0, "ok"), (stage, out))
            self.assertEqual(out.get("stage"), stage, out)
            self.assertIsInstance(out.get("entries"), list, (stage, out))
            self.assertTrue(out["entries"], (stage, out))
            self.assertIsInstance(out.get("summary"), str, (stage, out))
            self.assertTrue(out["summary"].strip(), (stage, out))

    def test_c1_every_entry_has_who_kind_target_why(self):
        for stage in STAGES:
            rc, out = self.needs(stage)
            self.assertEqual(out.get("verdict"), "ok", (stage, out))
            self.assertTrue(out["entries"], (stage, out))
            for entry in out["entries"]:
                self.assertEntryShape(entry)
            kinds = {e["kind"] for e in out["entries"]}
            self.assertIn("run", kinds, (stage, out))  # 어느 단계든 돌릴 명령이 하나는 있다

    # --- C1: 계획 ---
    def test_c1_plan_lists_work_folder_files_branch_add_commit_and_preflight(self):
        self.assertPlanList(self.entries("plan"), WORK, WORK_DIR)

    def test_c1_plan_without_work_folder_still_lists_and_does_not_create_it(self):
        self.remove_work_folders()
        self.assertPlanList(self.entries("plan"), WORK, WORK_DIR)
        self.assertFalse(os.path.exists(os.path.join(self.root, WORK_DIR)))
        self.assertFalse(os.path.exists(os.path.join(self.root, ".harness", "artifacts")))

    def test_c1_plan_for_new_work_name_points_only_at_that_work_folder(self):
        entries = self.entries("plan", work=NEW_WORK)
        self.assertPlanList(entries, NEW_WORK, NEW_WORK_DIR)
        for target in self.write_targets(entries):
            self.assertFalse(inside(target, WORK_DIR), target)  # 이미 있는 다른 작업의 폴더는 담지 않는다
        self.assertFalse(os.path.exists(os.path.join(self.root, NEW_WORK_DIR)))

    # --- C1, C3: 평가 ---
    def test_c1_eval_lists_eval_record_index_and_added_task_files(self):
        entries = self.entries("eval")
        targets = self.write_targets(entries)
        self.assertIn(WORK_DIR + "/INDEX.md", targets, entries)
        self.assertIn(WORK_DIR + "/tasks.json", targets, entries)
        labels = self.write_labels(entries)
        self.assertIn("eval-NN.md", labels, entries)
        self.assertIn("tasks/", labels, entries)
        # 설명서, 검수 기록, 프로그램 기록(state.json, checks/, logs/), 코드는 평가가 쓰는 곳이 아니다
        self.assertEqual(labels, {"eval-NN.md", "INDEX.md", "tasks.json", "tasks/"}, entries)
        self.assertOnlyConductorWithoutAgents(entries)

    def test_c1_eval_lists_read_only_git_work_folder_add_and_commit(self):
        entries = self.entries("eval")
        targets = self.run_targets(entries)
        self.assertIn(["git", "status", "--porcelain"], targets, entries)
        self.assertIn(["git", "rev-parse", "HEAD"], targets, entries)
        # 변경 비교는 git diff가 아니라 changes 명령 하나다 (커밋 번호도 닫는 괄호도 없다)
        changes = self.hb_runs(entries, "changes")
        self.assertEqual(len(changes), 1, entries)
        self.assertEqual(changes[0][-3:], ["changes", "--work", WORK], changes)
        self.assertEqual([t for t in targets if t[:2] == ["git", "diff"]], [], entries)
        runs = self.run_labels(entries)
        self.assertIn("git-add-work", runs, entries)
        self.assertIn("git-commit", runs, entries)
        self.assertEqual(runs, {"hb:changes", "git-read", "git-add-work", "git-commit"}, entries)

    def test_c3_eval_has_no_check_run_and_no_code_write(self):
        entries = self.entries("eval")
        for target in self.run_targets(entries):
            # 하네스 명령은 changes 말고는 없다 (평가는 preflight도 돌리지 않는다)
            self.assertIn(hb_command(target), (None, "changes"), target)
            self.assertFalse([w for w in target if "pytest" in w], target)
        for target in self.write_targets(entries):
            self.assertTrue(inside(target, WORK_DIR), target)
            self.assertNotIn(posixpath.normpath(target), ("app.py", "tests/test_new.py", "tests/test_app.py"))
        self.use_jest_contract()  # 계약의 테스트 명령이 따로 있는 저장소에서도 그 명령이 목록에 없다
        entries = self.entries("eval")
        for target in self.run_targets(entries):
            self.assertIn(hb_command(target), (None, "changes"), target)
            self.assertNotIn(JEST_COMMAND, target, target)
        self.assertEqual(self.run_labels(entries), {"hb:changes", "git-read", "git-add-work", "git-commit"}, entries)

    # --- C1, C3: 검수 ---
    def test_c1_review_lists_review_record_index_and_added_task_files(self):
        entries = self.entries("review")
        targets = self.write_targets(entries)
        self.assertIn(WORK_DIR + "/INDEX.md", targets, entries)
        self.assertIn(WORK_DIR + "/tasks.json", targets, entries)
        labels = self.write_labels(entries)
        self.assertIn("review-NN.md", labels, entries)
        self.assertIn("tasks/", labels, entries)
        self.assertEqual(labels, {"review-NN.md", "INDEX.md", "tasks.json", "tasks/"}, entries)
        self.assertOnlyConductorWithoutAgents(entries)

    def test_c1_review_lists_hb_review_read_only_git_work_folder_add_and_commit(self):
        entries = self.entries("review")
        reviews = self.hb_runs(entries, "review")
        self.assertTrue(reviews, entries)
        for target in reviews:
            self.assertEqual(option(target, "--work"), WORK, target)
            # --since가 없다 (평가 대상 커밋은 프로그램이 평가 기록 커밋에서 정한다). 값의 자리도 남지 않는다
            self.assertEqual([word for word in target if word.startswith("--since")], [], target)
            self.assertEqual(target[-3:], ["review", "--work", WORK], target)
        targets = self.run_targets(entries)
        self.assertIn(["git", "status", "--porcelain"], targets, entries)
        self.assertIn(["git", "rev-parse", "HEAD"], targets, entries)
        runs = self.run_labels(entries)
        self.assertIn("git-add-work", runs, entries)
        self.assertIn("git-commit", runs, entries)
        self.assertEqual(runs, {"hb:review", "git-read", "git-add-work", "git-commit"}, entries)

    def test_c3_review_has_no_code_write(self):
        entries = self.entries("review")
        self.assertTrue(self.write_targets(entries), entries)
        for target in self.write_targets(entries):
            self.assertTrue(inside(target, WORK_DIR), target)
            self.assertNotIn(posixpath.normpath(target), ("app.py", "tests/test_new.py", "tests/test_app.py"))
            self.assertFalse(write_label(target, WORK_DIR).startswith("other:"), target)

    # --- C1: 개발 단계를 --task 없이 ---
    def test_c1_dev_without_task_lists_only_preflight_baseline_status_git_and_index_write(self):
        entries = self.entries("dev")
        preflights = self.hb_runs(entries, "preflight")
        self.assertTrue(preflights, entries)
        for target in preflights:
            self.assertEqual(option(target, "--work"), WORK, target)
            self.assertNotIn("--task", target, target)
        baselines = self.hb_runs(entries, "baseline")
        self.assertTrue(baselines, entries)
        for target in baselines:
            self.assertEqual(option(target, "--work"), WORK, target)
        self.assertTrue([t for t in self.run_targets(entries) if t[:2] == ["git", "status"]], entries)
        # 할 일의 검사·완료, 올리기, 커밋은 시작할 때의 것이 아니다
        self.assertEqual(self.run_labels(entries), {"hb:preflight", "hb:baseline", "git-read"}, entries)
        # 바탕 검사가 ok면 summary를 진행표에 적는다(개발 문서 "시작할 때"). 그래서 진행표 쓰기는 꼭 있어야 한다.
        # 필요 이상으로 준 권한은 대조에서 멈춤이라, 목록에 없으면 띄우는 쪽이 손으로 더해 줄 수도 없다.
        self.assertIn(WORK_DIR + "/INDEX.md", self.write_targets(entries), entries)
        # 쓰기는 그것뿐이다. 할 일의 파일(app.py, tests/test_new.py)은 --task를 줄 때의 것이다
        self.assertEqual(self.write_labels(entries), {"INDEX.md"}, entries)
        self.assertOnlyConductorWithoutAgents(entries)

    # --- C3: 없어야 할 것 ---
    def test_c3_no_stage_lists_push_merge_deploy_or_write_outside_work_folder(self):
        for stage in STAGES:
            entries = self.entries(stage)
            for entry in entries:
                target = entry["target"]
                if entry["kind"] == "run":
                    for word in FORBIDDEN_WORDS:
                        self.assertNotIn(word, target, (stage, entry))
                    self.assertFalse([w for w in deploy_checked_words(target) if "deploy" in w.lower() or "배포" in w],
                                     (stage, entry))
                    self.assertNotEqual(target[0], "gh", (stage, entry))
                elif entry["kind"] == "write":
                    self.assertTrue(inside(target, WORK_DIR), (stage, entry))
                if entry["who"] == "reviewer":  # 검토자에게는 쓰기와 실행이 없다
                    self.assertNotIn(entry["kind"], ("write", "run"), (stage, entry))
            for target in self.run_targets(entries):
                if target[:2] == ["git", "add"]:
                    self.assertEqual(run_label(target, WORK_DIR), "git-add-work", (stage, target))

    # --- C1: 멈추는 경우 ---
    def test_c1_missing_work_folder_stops_for_dev_eval_and_review(self):
        for stage in ("dev", "eval", "review"):
            rc, out = self.needs(stage)
            self.assertEqual((rc, out.get("verdict")), (0, "ok"), (stage, out))  # 폴더가 있을 때는 낸다
        self.remove_work_folders()
        for stage in ("dev", "eval", "review"):
            rc, out = self.needs(stage)
            self.assertStop(rc, out)
            self.assertIn(MISSING_WORK, out["reason"], (stage, out))
        rc, out = self.needs("eval", work=NEW_WORK)
        self.assertStop(rc, out)
        self.assertFalse(os.path.exists(os.path.join(self.root, WORK_DIR)))

    def test_c1_task_option_stops_for_plan_eval_and_review(self):
        for stage in ("plan", "eval", "review"):
            rc, out = self.needs(stage)
            self.assertEqual((rc, out.get("verdict")), (0, "ok"), (stage, out))  # --task가 없으면 낸다
            rc, out = self.needs(stage, "--task", TASK["id"])  # 목록에 있는 번호여도 멈춘다
            self.assertStop(rc, out)
            self.assertNotIn(MISSING_WORK, out["reason"], (stage, out))
        rc, out = self.needs("plan", "--task", TASK["id"], work=NEW_WORK)  # 작업 폴더가 없는 계획도 같다
        self.assertStop(rc, out)

    # --- C1: 아무것도 만들거나 고치지 않음 ---
    def test_c1_needs_leaves_repo_and_work_folder_files_and_contents_unchanged(self):
        self.fake_records()
        self.write("app.py", "def add(a, b):\n    return a + b\n\n# 커밋하지 않은 변경\n")
        self.assertEqual(self.record_paths(), ["state.json", "checks", "logs"])
        before = (self.repo_tree(), self.git_state())
        runs = [
            self.needs("plan"),
            self.needs("plan", work=NEW_WORK),
            self.needs("dev"),
            self.needs("eval"),
            self.needs("review"),
            self.needs("plan", "--task", "01"),
            self.needs("eval", "--task", "01"),
            self.needs("review", "--task", "01"),
            self.needs("dev", work=NEW_WORK),
            self.needs("eval", work=NEW_WORK),
            self.needs("review", work=NEW_WORK),
        ]
        self.assertEqual([out.get("verdict") for _, out in runs],
                         ["ok"] * 5 + ["stop"] * 6, runs)
        after = (self.repo_tree(), self.git_state())
        self.assertEqual(sorted(after[0][0]), sorted(before[0][0]))  # 파일 목록
        self.assertEqual(after[0][1], before[0][1])  # 폴더 목록
        self.assertEqual(after[0][0], before[0][0])  # 파일 내용
        self.assertEqual(after[1], before[1])  # 커밋, 브랜치, 인덱스, 작업 트리 상태
        self.assertFalse(os.path.exists(os.path.join(self.root, NEW_WORK_DIR)))

    def test_c1_needs_before_any_record_creates_no_state_checks_or_logs(self):
        self.assertEqual(self.record_paths(), [])
        before = self.repo_tree()
        for stage in STAGES:
            rc, out = self.needs(stage)
            self.assertEqual((rc, out.get("verdict")), (0, "ok"), (stage, out))
        rc, out = self.needs("plan", work=NEW_WORK)
        self.assertEqual((rc, out.get("verdict")), (0, "ok"), out)
        self.assertEqual(self.record_paths(), [])
        self.assertEqual(self.record_paths(NEW_WORK_DIR), [])
        self.assertFalse(os.path.exists(os.path.join(self.root, NEW_WORK_DIR)))
        self.assertEqual(self.repo_tree(), before)
        self.assertEqual(self.git("status", "--porcelain"), "")

    # --- 제약: 기존 명령의 판정은 그대로 ---
    def test_other_commands_still_stop_when_work_folder_is_missing(self):
        rc, out = self.needs("plan", work=NEW_WORK)
        self.assertEqual((rc, out.get("verdict")), (0, "ok"), out)  # 계획 단계의 needs만 폴더 없이 낸다
        stopped = {"verdict": "stop", "reason": MISSING_WORK + ": " + NEW_WORK_DIR}
        for args in (
                ["preflight", "--work", NEW_WORK],
                ["baseline", "--work", NEW_WORK],
                ["check", "--work", NEW_WORK, "--task", "01", "--phase", "red"],
                ["done", "--work", NEW_WORK, "--task", "01"],
                ["review", "--work", NEW_WORK, "--since", "HEAD"],
                ["setup-fix", "--work", NEW_WORK, "--baseline"]):
            rc, out = self.hb(*args)
            self.assertEqual((rc, out), (1, stopped), args)
        self.assertFalse(os.path.exists(os.path.join(self.root, NEW_WORK_DIR)))
        self.assertEqual(self.git("status", "--porcelain"), "")


if __name__ == "__main__":
    unittest.main()
