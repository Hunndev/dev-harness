#!/usr/bin/env python3
"""hb: 검사를 직접 돌려 판정하고 기록하는 작은 프로그램.

명령은 여덟이다.
  needs     필요 권한 목록. 단계마다 누가, 무엇을(쓰기, 실행, 보조 AI 부르기), 어디에 또는 어떤 명령으로, 왜 필요한지를 낸다.
            검사를 돌리지 않고, 아무것도 만들거나 고치지 않는다. 계획 단계는 작업 폴더가 없어도 낸다.
            개발 단계에 --task 를 주면 그 할 일 하나의 목록을 역할별로 낸다(지휘와 구현자. 검토자는 항목이 없다).
            검사 계약의 aux(부가 검사 명령)는 이 목록에서만 읽고, 모양이 틀리면 틀린 자리를 적어 멈춘다.
            --format claude 는 같은 목록을 Claude Code 실행 옵션의 글자로 더 낸다(tools, allowed, unrendered).
            --granted 는 실제로 줄 규칙들을 allowed와 글자 그대로 견주어, 빠짐이나 넘침이 있으면 멈춘다.
  preflight 시작 전 검증. 검사를 돌리지 않고, 돌려도 완료 증거가 안 되는 경우(환경, 증거 경로, 범위, 시간)를
            미리 막는다. 제품 결과, 환경, 보조검증을 따로 적는다. 기록을 만들거나 고치지 않는다.
  baseline  바탕 검사. 작업 트리가 깨끗한지 보고, 전체 검사를 돌려 원래 깨져 있는 테스트를 적는다. 작업마다 한 번.
  check     할 일의 검사. --phase red 는 "제대로 실패하는가", green 은 "통과했고 새로 깨진 것이 없는가".
  done      완료. 통과한 그 코드가 그대로 커밋에 올라가 있을 때만 완료로 표시한다.
  setup-fix 준비 데이터 정정. --phase before 는 고치기 전의 실패를 남기고, after 는 같은 인자로 다시 돌려
            이름 목록이 같고 실패가 모두 통과하고 나빠진 것이 없을 때만 인정한다. 테스트 쪽 변경은 logs/에 남긴다.
            지금 실패 확인에 기댄 정정만 판정에 쓴다. 앞 실패 확인에 기댄 정정은 기록으로만 남는다.
            --baseline 은 바탕 검사의 정정. 바탕 검사 기록을 고치기 전으로 보고 같은 인자로 지금 커밋을 돌려,
            인정되면 기록(baseline.setup_fix)과 변경 기록만 남긴다. 판정의 "원래 깨져 있던 것"은 그대로다.
  review    검수 검사. 할 일이 모두 완료됐고, 평가 뒤에 바뀐 것이 관리 기록뿐이고, 바탕 검사 뒤에 바뀐 파일이
            할 일들의 허락된 파일 안이고, 전체 검사를 새로 돌려 새로 깨진 것이 없고 할 일마다의 테스트가 통과하는지 본다.
  changes   평가가 읽을 변경 기록. 시작 커밋(바탕 검사 커밋)부터 지금 커밋까지 작업 폴더 밖에서 커밋으로 바뀐 것을
            logs/changes-<지금 커밋 앞 12자>.diff.log 에 바이트 그대로 쓴다. 검사를 돌리지 않고, state.json과 checks/를
            만들거나 고치지 않는다. 커밋되지 않은 변경이 있거나 시작 커밋에서 이어지지 않으면 쓰지 않고 멈춘다.

판정은 테스트 도구가 낸 보고서 파일의 테스트 항목을 이름으로 읽어서 한다.
합계 숫자, 종료 코드, 화면 출력은 읽지 않는다. 뜻이나 품질은 판단하지 않는다.

테스트 도구는 검사 계약의 runner로 고른다.
  pytest  이 프로그램을 돌리는 파이썬의 pytest를 쓴다. 보고서는 JUnit.
  jest    계약의 command(명령 목록) 뒤에 인자와 --json --outputFile 을 붙여 돌린다.
  gradle  계약의 command 뒤에 인자를 붙여 돌린다. 결과는 Gradle이 늘 같은 폴더(계약의 report_dir)에
          클래스마다 한 파일씩 쓰므로, 돌리기 전에 그 폴더의 결과 파일을 치우고 돌린 뒤 모아 읽는다.
  xcodebuild  계약의 command 뒤에 인자와 -resultBundlePath 를 붙여 돌린다. 결과 묶음(.xcresult)은
          Xcode에 든 xcresulttool로 읽는다.
Python 표준 라이브러리만 쓴다.
"""
import argparse
import datetime
import fnmatch
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

WORK_ROOT = ".harness/artifacts/work"
CONTRACT = ".harness/docs/checks.json"
CONTRACT_KEYS = ("runner", "full_args", "timeout_seconds", "test_globs")
TASK_KEYS = ("id", "kind", "allowed_files", "check_args")
RUNNERS = ("pytest", "jest", "gradle", "xcodebuild")
RANK = {"passed": 0, "skipped": 1, "failure": 2, "error": 3}
JEST_KIND = {"passed": "passed", "failed": "failure", "pending": "skipped", "skipped": "skipped",
             "todo": "skipped", "disabled": "skipped"}
XC_KIND = {"Passed": "passed", "Failed": "failure", "Skipped": "skipped", "Expected Failure": "skipped"}
XC_BUNDLES = ("Unit test bundle", "UI test bundle")
FILE_FAILED = "(파일 실행 실패)"
SETUP_ERRORS = ("ImportError", "ModuleNotFoundError", "SyntaxError", "Error: Cannot find module")
NOT_RAN = {
    "not_run": "검사가 실행되지 않음 (이번 실행에서 새 보고서가 나오지 않았거나 실행된 테스트가 0개)",
    "timeout": "검사가 제한 시간을 넘김",
}


class Stop(Exception):
    """판정이 ok가 아닐 때. out이 그대로 출력된다."""

    def __init__(self, verdict, reason, **extra):
        super().__init__(reason)
        self.out = dict(verdict=verdict, reason=reason, **extra)


# --- git과 지문 ---
def git(repo, *args):
    r = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)
    if r.returncode != 0:
        raise Stop("stop", "git 명령이 실패함: git " + " ".join(args[:2]))
    return r.stdout


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(repo, rel):
    try:
        with open(os.path.join(repo, rel), "rb") as f:
            return sha(f.read())
    except (FileNotFoundError, IsADirectoryError):
        return "없음"


def changed(ctx):
    """마지막 커밋과 다른 파일(새 파일 포함). 이 작업의 작업 폴더는 뺀다."""
    out = git(ctx.repo, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all")
    paths = {e[3:] for e in out.split("\0") if len(e) > 3}
    return sorted(p for p in paths if not p.startswith(ctx.work_rel + "/"))


def snapshot(ctx):
    """지금 코드 상태의 지문: 마지막 커밋 + 바뀐 파일마다 내용의 지문."""
    head = git(ctx.repo, "rev-parse", "HEAD").strip()
    paths = changed(ctx)
    body = json.dumps([head] + [[p, file_hash(ctx.repo, p)] for p in paths])
    return sha(body.encode()), paths, head


def committed_since(ctx, base):
    """base부터 HEAD까지 커밋으로 바뀐 파일(지운 것 포함). 이 작업의 작업 폴더는 뺀다."""
    out = git(ctx.repo, "diff", "--name-only", "-z", "--no-renames", base, "HEAD")
    return sorted(p for p in out.split("\0") if p and not p.startswith(ctx.work_rel + "/"))


def is_test_file(ctx, path):
    """검사 계약의 test_globs에 걸린 파일인가 (경로 전체나 파일 이름으로)."""
    return any(fnmatch.fnmatch(path, g) or fnmatch.fnmatch(os.path.basename(path), g)
               for g in ctx.contract["test_globs"])


def test_fingerprint(ctx, check_args):
    """테스트 관련 파일과 확인 명령의 지문."""
    files = set(git(ctx.repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0"))
    picked = sorted(f for f in files if f and is_test_file(ctx, f))
    body = json.dumps([list(check_args)] + [[p, file_hash(ctx.repo, p)] for p in picked])
    return sha(body.encode())


def test_tree(ctx):
    """테스트 쪽 파일(git에 없는 새 파일 포함, .gitignore 제외는 따름, 작업 폴더 제외)을 git 트리로 적고 그 ID를 낸다.

    임시 인덱스 파일(GIT_INDEX_FILE)에만 올리므로 사용자의 인덱스와 작업 트리는 바뀌지 않는다. 임시 파일은 끝나면 지운다.
    """
    files = set(git(ctx.repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0"))
    picked = sorted(f for f in files if f and is_test_file(ctx, f) and not f.startswith(ctx.work_rel + "/") and (
        os.path.isfile(os.path.join(ctx.repo, f)) or os.path.islink(os.path.join(ctx.repo, f))))  # 지운 파일은 트리에 없다
    tmp = tempfile.mkdtemp(prefix="hb-index-")
    try:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(tmp, "index"))
        for cmd, data in ((["update-index", "--add", "-z", "--stdin"], "".join(p + "\0" for p in picked)),
                          (["write-tree"], None)):
            r = subprocess.run(["git", *cmd], cwd=ctx.repo, input=data, capture_output=True, text=True, env=env)
            if r.returncode != 0:
                raise Stop("stop", "git 명령이 실패함: git " + cmd[0])
        return r.stdout.strip()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def outside_files(ctx):
    """마지막 커밋과 다른 파일 가운데 test_globs 밖인 것과 그 내용 지문. 작업 폴더는 뺀다."""
    return {p: file_hash(ctx.repo, p) for p in changed(ctx) if not is_test_file(ctx, p)}


# --- 보고서 읽기와 검사 실행 ---
def parse_junit(path):
    """보고서의 테스트 항목을 (이름, 결과, 메시지 첫 줄) 목록으로 낸다. 합계 숫자는 읽지 않는다."""
    cases = {}
    for c in ET.parse(path).getroot().iter("testcase"):
        tid = "%s::%s" % (c.get("classname", ""), c.get("name", ""))
        kind, msg = "passed", ""
        for ch in c:
            if ch.tag in RANK and RANK[ch.tag] > RANK[kind]:
                kind = ch.tag
                msg = ((ch.get("message") or "").strip().splitlines() or [""])[0]
        if tid not in cases or RANK[kind] > RANK[cases[tid][1]]:
            cases[tid] = (tid, kind, msg)
    return list(cases.values())


def first_line(text):
    return ((text or "").strip().splitlines() or [""])[0]


def parse_jest(path, repo):
    """Jest의 --json 보고서를 (이름, 결과, 메시지 첫 줄) 목록으로 낸다. 합계 숫자는 읽지 않는다.

    이름은 "저장소 기준 파일 경로::테스트 전체 이름"이다. 한 파일에 같은 이름이 둘이면 나쁜 쪽을 남긴다.
    파일이 통째로 실행되지 못하면 항목이 0개로 나오므로, 실패한 파일에 실패 항목이 없으면
    그 파일 몫의 오류 항목을 하나 만든다.
    """
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    root = os.path.realpath(repo)
    cases = {}

    def put(tid, kind, msg):
        if tid not in cases or RANK[kind] > RANK[cases[tid][1]]:
            cases[tid] = (tid, kind, msg)

    for suite in data.get("testResults", []):
        rel = os.path.relpath(os.path.realpath(suite.get("name", "")), root)
        items = suite.get("assertionResults") or []
        for item in items:
            kind = JEST_KIND.get(item.get("status"), "error")  # 모르는 결과는 통과로 치지 않는다
            put("%s::%s" % (rel, item.get("fullName", "")), kind, first_line((item.get("failureMessages") or [""])[0]))
        if suite.get("status") == "failed" and not any(i.get("status") == "failed" for i in items):
            put("%s::%s" % (rel, FILE_FAILED), "error", first_line(suite.get("message")))
    return list(cases.values())


def xcresult_cases(data):
    """xcresulttool이 낸 테스트 나무에서 "Test Case" 마디를 (이름, 결과, 메시지 첫 줄) 목록으로 낸다.

    이름은 "테스트 묶음 이름/묶음 안의 식별자"로, -only-testing 에 적는 모양과 같다. 화면에 보이는 이름은
    서로 겹칠 수 있어 쓰지 않는다. 인자가 여럿인 테스트는 테스트 하나로 읽는다. 같은 이름이 둘이면 나쁜 쪽을 남긴다.
    """
    cases = {}

    def message(node):
        for child in node.get("children") or []:
            found = first_line(child.get("name")) if child.get("nodeType") == "Failure Message" else message(child)
            if found:
                return found
        return ""

    def walk(node, bundle, suites):
        node_type, name = node.get("nodeType"), node.get("name") or ""
        if node_type == "Test Case":
            tid = "%s/%s" % (bundle, node.get("nodeIdentifier") or "/".join(suites + [name]))
            kind = XC_KIND.get(node.get("result"), "error")  # 모르는 결과는 통과로 치지 않는다
            if tid not in cases or RANK[kind] > RANK[cases[tid][1]]:
                cases[tid] = (tid, kind, message(node))
            return
        for child in node.get("children") or []:
            walk(child, name if node_type in XC_BUNDLES else bundle,
                 suites + [name] if node_type == "Test Suite" else suites)

    for node in data.get("testNodes") or []:
        walk(node, "", [])
    return list(cases.values())


def parse_xcresult(bundle, timeout):
    """결과 묶음(.xcresult)을 Xcode에 든 xcresulttool로 읽는다. 뽑은 것은 파일로 남기지 않는다."""
    r = subprocess.run(["xcrun", "xcresulttool", "get", "test-results", "tests", "--path", bundle, "--compact"],
                       capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise ValueError("xcresulttool이 실패함")
    return xcresult_cases(json.loads(r.stdout))


def junit_files(folder):
    """폴더 바로 아래의 결과 파일(.xml). 하위 폴더는 보지 않는다."""
    try:
        names = sorted(os.listdir(folder))
    except FileNotFoundError:
        return []
    return [p for p in (os.path.join(folder, n) for n in names if n.endswith(".xml")) if os.path.isfile(p)]


def gather_junit(folder, report):
    """폴더의 결과 파일들을 보고서 한 파일로 모은다. 하나도 없으면 보고서를 만들지 않는다(미실행으로 읽힌다)."""
    files = junit_files(folder)
    if files:
        root = ET.Element("testsuites")
        for p in files:  # extend에 넘기면 읽기 오류가 다른 오류로 바뀌어 나온다
            root.append(ET.parse(p).getroot())
        ET.ElementTree(root).write(report, encoding="utf-8", xml_declaration=True)


def broken_ids(cases):
    return sorted(c[0] for c in cases if c[1] in ("failure", "error"))


def is_load_error(case):
    """가져오기·문법 오류인가. 메시지가 SETUP_ERRORS로 시작하거나, 테스트 파일을 통째로 불러오지 못한 항목
    (pytest JUnit의 "collection failure", jest의 FILE_FAILED 항목)이다. 실행기마다 갈래를 두지 않는다."""
    tid, kind, msg = case
    return kind in ("failure", "error") and (
        msg.startswith(SETUP_ERRORS) or msg == "collection failure" or tid.endswith("::" + FILE_FAILED))


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def report_ext(ctx):
    return {"jest": ".json", "xcodebuild": ".xcresult"}.get(ctx.contract["runner"], ".xml")


def read_report(ctx, runner, report):
    """보고서를 실행기에 맞는 해석기로 읽어 테스트 항목 목록을 낸다. Gradle의 보고서는 모아 둔 JUnit 한 파일이다."""
    if runner == "xcodebuild":
        return parse_xcresult(report, ctx.contract["timeout_seconds"])
    return parse_jest(report, ctx.repo) if runner == "jest" else parse_junit(report)


def run_check(ctx, label, args):
    """검사를 새 보고서 파일로 돌린다. (테스트 항목, 기록 파일 이름)을 낸다.

    보고서 이름은 실행마다 새로 짓는다. 실행 뒤 그 파일이 없으면 "미실행"이다.
    """
    logs = os.path.join(ctx.work, "logs")
    checks = os.path.join(ctx.work, "checks")
    os.makedirs(logs, exist_ok=True)
    os.makedirs(checks, exist_ok=True)
    stamp = "%s-%s-%d" % (label, time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()), os.getpid())
    runner = ctx.contract["runner"]
    report_name = stamp + report_ext(ctx)
    report = os.path.join(logs, report_name)
    log = os.path.join(logs, stamp + ".log")
    if os.path.exists(report):
        raise Stop("stop", "같은 이름의 보고서가 이미 있음. 잠시 뒤 다시 실행")
    start = time.time()
    ran, exit_code, cases = "ran", None, []
    if runner == "jest":
        command = [*ctx.contract["command"], *args, "--json", "--outputFile=" + report]
        env = dict(os.environ, CI="true")  # 지켜보기(watch) 모드로 들어가 멈춰 있지 않게
    elif runner == "gradle":
        command, env = [*ctx.contract["command"], *args], None
        for old in junit_files(ctx.report_dir):  # 남아 있던 결과를 이번 결과로 읽지 않게
            os.remove(old)
    elif runner == "xcodebuild":
        command, env = [*ctx.contract["command"], *args, "-resultBundlePath", report], None
    else:
        command, env = [sys.executable, "-m", "pytest", *args, "--junitxml=" + report], None
    try:
        with open(log, "wb") as f:
            exit_code = subprocess.run(
                command, cwd=ctx.repo, stdout=f, stderr=subprocess.STDOUT, env=env,
                timeout=ctx.contract["timeout_seconds"]).returncode
    except subprocess.TimeoutExpired:
        ran = "timeout"
    except OSError:
        ran = "not_run"  # 명령을 찾지 못했거나 실행할 수 없음
    if ran == "ran":
        try:
            if runner == "gradle":
                gather_junit(ctx.report_dir, report)
            cases = read_report(ctx, runner, report)
        except (FileNotFoundError, ValueError, ET.ParseError, subprocess.TimeoutExpired):
            cases = []
        if not cases:
            ran = "not_run"
    with open(log, "rb") as f:
        log_sha = sha(f.read())
    name = "%03d-%s.json" % (len(os.listdir(checks)) + 1, label)
    record = {
        "label": label, "runner": runner, "args": list(args), "ran": ran, "exit_code": exit_code,
        "total": len(cases), "counts": {k: sum(1 for c in cases if c[1] == k) for k in RANK},
        "broken": broken_ids(cases), "report": "logs/" + report_name, "log_sha256": log_sha,
        "head": git(ctx.repo, "rev-parse", "HEAD").strip(), "seconds": round(time.time() - start), "at": now(),
        "cases": sorted([c[0], c[1]] for c in cases),  # 테스트 이름과 결과 목록
    }
    save_json(os.path.join(checks, name), record)
    if ran != "ran":
        raise Stop(ran, NOT_RAN[ran], record="checks/" + name)
    return cases, "checks/" + name


# --- 상태 파일 ---
def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


def load_json(path, what):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        raise Stop("stop", "%s 파일이 없음: %s" % (what, os.path.basename(path)))
    except ValueError:
        raise Stop("stop", "%s 파일을 읽을 수 없음: %s" % (what, os.path.basename(path)))


class Ctx:
    def __init__(self, args, need_work=True):
        self.repo = os.path.abspath(args.repo) if args.repo else git(os.getcwd(), "rev-parse", "--show-toplevel").strip()
        self.contract = load_json(os.path.join(self.repo, CONTRACT), "검사 계약")
        missing = [k for k in CONTRACT_KEYS if k not in self.contract]
        if missing:
            raise Stop("stop", "검사 계약에 빠진 항목: " + ", ".join(missing))
        runner = self.contract["runner"]
        if runner not in RUNNERS:
            raise Stop("stop", "이번 판은 pytest, jest, gradle, xcodebuild의 결과만 읽음")
        command = self.contract.get("command")
        if runner != "pytest" and not (
                isinstance(command, list) and command and all(isinstance(c, str) for c in command)):
            raise Stop("stop", "검사 계약에 빠진 항목: command (테스트를 돌리는 명령 목록)")
        if runner == "gradle":
            self.report_dir = self.safe_report_dir()
        self.work_rel = WORK_ROOT + "/" + args.work
        self.work = os.path.join(self.repo, self.work_rel)
        if need_work and not os.path.isdir(self.work):  # 계획 단계의 needs만 작업 폴더 없이 온다 (계획이 폴더를 만든다)
            raise Stop("stop", "작업 폴더가 없음: " + self.work_rel)
        self.state_path = os.path.join(self.work, "state.json")

    def safe_report_dir(self):
        """Gradle이 결과를 쓰는 폴더. 그 안의 결과 파일을 지우므로, 저장소 안의 git 제외 폴더일 때만 받는다."""
        rel = self.contract.get("report_dir")
        if not isinstance(rel, str) or not rel:
            raise Stop("stop", "검사 계약에 빠진 항목: report_dir (Gradle이 테스트 결과를 쓰는 폴더)")
        full = os.path.realpath(os.path.join(self.repo, rel))
        inside = full.startswith(os.path.realpath(self.repo) + os.sep)  # git도 밖의 경로를 거절하지만 지우는 일이라 한 번 더 본다
        if not inside or subprocess.run(["git", "check-ignore", "-q", os.path.join(rel, "x.xml")],
                                        cwd=self.repo, capture_output=True).returncode != 0:
            raise Stop("stop", "검사 계약의 report_dir이 저장소 안의 git 제외 폴더가 아님")
        return full

    def state(self):
        if not os.path.exists(self.state_path):
            raise Stop("stop", "바탕 검사를 먼저 돌려야 함")
        return load_json(self.state_path, "상태")

    def task(self, task_id):
        tasks = load_json(os.path.join(self.work, "tasks.json"), "할 일 목록").get("tasks", [])
        found = [t for t in tasks if t.get("id") == task_id]
        if len(found) != 1:
            raise Stop("stop", "할 일 목록에서 찾을 수 없음: " + task_id)
        missing = [k for k in TASK_KEYS if k not in found[0]]
        if missing:
            raise Stop("stop", "할 일에 빠진 항목: " + ", ".join(missing))
        if found[0]["kind"] not in ("feature", "bug"):
            raise Stop("stop", "이번 판은 새 기능(feature)과 버그(bug)만 다룸")
        return found[0]


def outside_allowed(paths, allowed):
    return [p for p in paths if not any(p == a or fnmatch.fnmatch(p, a) for a in allowed)]


def repo_relative(repo, path):
    """경로를 저장소 기준 상대 경로로 정리한다. 저장소 밖이면 None."""
    full = os.path.normpath(os.path.join(repo, path))  # 절대 경로는 그대로, 상대 경로는 저장소 기준
    for base in (os.path.abspath(repo), os.path.realpath(repo)):  # 심볼릭 링크 아래 저장소도 같은 저장소로 본다
        rel = os.path.relpath(full, base)
        if rel != os.pardir and not rel.startswith(os.pardir + os.sep):
            return rel.replace(os.sep, "/")
    return None


def logs_not_ignored(ctx):
    """작업 폴더의 logs/가 git 제외가 아니면 그 이유를 낸다. 제외면 None."""
    for name in ("x.log", "x" + report_ext(ctx)):  # 화면 기록과 보고서 둘 다 git에 들어가면 안 된다
        ignored = subprocess.run(["git", "check-ignore", "-q", ctx.work_rel + "/logs/" + name], cwd=ctx.repo)
        if ignored.returncode != 0:
            return "작업 폴더의 logs/가 git 제외 목록에 없음 (%s 파일이 git에 들어갈 수 있음)" % name[1:]
    return None


# --- 명령 ---
def environment_problems(ctx):
    """검사를 돌릴 수 없는 환경이면 그 이유 목록. 실제로 돌리지는 않는다."""
    runner = ctx.contract["runner"]
    if runner == "pytest":  # run_check는 이 프로그램을 돌리는 파이썬으로 pytest를 부른다
        try:
            found = importlib.util.find_spec("pytest") is not None
        except (ImportError, ValueError):
            found = False
        if not found:
            return ["이 파이썬에서 pytest를 찾을 수 없음: " + sys.executable]
        return []
    command = ctx.contract["command"][0]
    if os.sep in command:
        found = shutil.which(os.path.join(ctx.repo, command))  # 검사는 저장소에서 돈다
    else:  # PATH의 상대 항목도 저장소 기준으로 푼다
        entries = os.environ.get("PATH", os.defpath).split(os.pathsep)
        found = shutil.which(command, path=os.pathsep.join(os.path.join(ctx.repo, e) for e in entries))
    if not found:
        return ["검사 명령을 찾을 수 없음: " + command]
    return []


def parse_deadline(text):
    """UTC ISO 8601 시각을 초로 낸다. 시간대가 없으면 UTC로 읽는다."""
    try:
        when = datetime.datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text)
    except ValueError:
        raise Stop("stop", "deadline 형식이 틀림")
    if when.tzinfo is None:
        when = when.replace(tzinfo=datetime.timezone.utc)
    return when.timestamp()


def cmd_preflight(ctx, args):
    """시작 전 검증. 검사를 돌리지 않고, state.json, checks/, logs/를 만들거나 고치지 않는다."""
    deadline = parse_deadline(args.deadline) if args.deadline is not None else None
    task = ctx.task(args.task) if args.task else None
    blocked = {}
    env = environment_problems(ctx)
    if env:
        blocked["environment"] = env
    problem = logs_not_ignored(ctx)
    if problem:
        blocked["evidence"] = [problem + ". 이 경로로 낸 결과는 완료 증거가 될 수 없음"]
    if args.aux:
        if task is None:
            blocked["scope"] = ["--aux는 --task와 함께 줘야 함 (어느 할 일의 범위인지 알 수 없음)"]
        else:
            scope = []
            for p in args.aux:
                rel = repo_relative(ctx.repo, p)
                if rel is None:
                    scope.append("%s: 저장소 밖. 경로 변경 필요" % p)
                elif outside_allowed([rel], task["allowed_files"]):
                    scope.append("%s: 할 일 %s의 바꿔도 되는 파일 밖. 경로 변경 필요" % (p, task["id"]))
            if scope:
                blocked["scope"] = scope
    out = {"outcome": {"product": "not_run", "environment": "blocked" if env else "ok",
                       "aux": "incomplete" if args.aux else "none"}}
    if task is not None and os.path.exists(ctx.state_path):  # 바탕 검사 전이면 제품 결과는 없음
        entry = ctx.state().get("tasks", {}).get(task["id"], {})
        green = entry.get("green")
        if green:
            out["outcome"]["product"] = "pass" if green.get("ok") else "fail"
        if green and green.get("ok"):
            snap, paths, head = snapshot(ctx)
            if snap == green["snapshot"]:
                out["reuse"] = "same_source"
            else:  # green 기록에는 파일마다의 지문이 없어 어느 파일이 바뀌었는지 가릴 수 없다. 지금 바뀐 것과 사라진 것 전부
                out["reuse"] = "changed"
                base = entry.get("red", {}).get("head")  # green은 HEAD가 실패 확인 때와 같을 때만 기록된다
                if base and base != head:  # green 뒤 커밋으로 바뀐 것도
                    paths = paths + committed_since(ctx, base)
                out["review_paths"] = sorted(set(paths) | set(green["paths"]))
    if deadline is not None:
        remaining = int(deadline - time.time())
        needed = ctx.contract["timeout_seconds"] + args.margin
        out["time"] = {"remaining_seconds": remaining, "needed_seconds": needed}
        if remaining < needed:
            blocked["time"] = ["남은 시간 %d초가 필요한 시간 %d초(검사 제한 시간 + 여유)보다 짧음" % (remaining, needed)]
    outcome = out["outcome"]
    summary = "제품 %s, 환경 %s, 보조검증 %s" % (outcome["product"], outcome["environment"], outcome["aux"])
    if blocked:
        raise Stop("stop", "시작 전 검증에서 막힘: " + ", ".join(sorted(blocked)),
                   blocked=blocked, summary=summary, **out)
    return {"verdict": "ok", "blocked": {}, "summary": "시작 전 검증 통과. " + summary, **out}


def cmd_baseline(ctx, args):
    if os.path.exists(ctx.state_path):  # 다시 돌리면 완료 기록과 "원래 깨져 있던 것"이 지워진다
        raise Stop("stop", "바탕 검사는 이 작업에서 이미 했음. 다시 하지 않고 이어서 하면 됨")
    dirty = changed(ctx)
    if dirty:
        raise Stop("stop", "작업 트리에 커밋되지 않은 변경이 있음. 깨끗한 상태에서 시작해야 함", dirty=dirty)
    problem = logs_not_ignored(ctx)
    if problem:
        raise Stop("stop", problem)
    cases, record = run_check(ctx, "baseline", ctx.contract["full_args"])
    broken = broken_ids(cases)
    state = {
        "version": 1, "work": args.work, "tool": args.tool, "tasks": {},
        "baseline": {
            "head": git(ctx.repo, "rev-parse", "HEAD").strip(),
            "branch": git(ctx.repo, "rev-parse", "--abbrev-ref", "HEAD").strip(),
            "broken": broken, "total": len(cases), "record": record, "at": now(),
        },
    }
    save_json(ctx.state_path, state)
    return {"verdict": "ok", "broken": broken, "record": record,
            "summary": "바탕 검사 끝. 테스트 %d개, 원래 깨져 있던 것 %d건" % (len(cases), len(broken))}


def known_broken(state, task_id=None):
    """고친 것을 뺀 "원래 깨져 있던 것". 완료된 할 일들과 지금 할 일(task_id)의 실패 확인 기록에 남은 repairs를 뺀다."""
    known = set(state["baseline"]["broken"])
    for tid, entry in state.get("tasks", {}).items():
        if entry.get("done") or tid == task_id:
            known -= set((entry.get("red") or {}).get("repairs") or [])
    return known


def task_repairs(state, task):
    """할 일이 고칠 원래 깨진 테스트의 이름(정렬, 한 번씩). 없거나 빈 목록이면 빈 목록. 틀리면 테스트를 돌리기 전에 멈춘다."""
    if "repairs" not in task or task["repairs"] == []:
        return []
    repairs = task["repairs"]
    if not isinstance(repairs, list):
        raise Stop("stop", "할 일의 repairs가 문자열 목록이 아님", tests=[json.dumps(repairs, ensure_ascii=False)])
    bad = [r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)
           for r in repairs if not isinstance(r, str) or not r]
    if bad:
        raise Stop("stop", "할 일의 repairs에 문자열이 아니거나 빈 이름이 있음", tests=bad)
    repairs = sorted(set(repairs))
    if task["kind"] != "bug":
        raise Stop("stop", "repairs는 버그(bug) 할 일에만 적을 수 있음", tests=repairs)
    was_broken = set(state["baseline"]["broken"])
    unknown = [r for r in repairs if r not in was_broken]
    if unknown:
        raise Stop("stop", "repairs에 바탕 검사에서 깨져 있지 않던 테스트가 있음", tests=unknown)
    return repairs


def check_red(ctx, state, task):
    repairs = task_repairs(state, task)
    cases, record = run_check(ctx, task["id"] + "-red", task["check_args"])
    if repairs:  # 고친다던 테스트는 이번 실행에서 본문 실패여야 한다(없음, 통과, 건너뜀, 오류, 가져오기·문법 오류는 아님)
        body_failed = {c[0] for c in cases if c[1] == "failure" and not is_load_error(c)}
        not_failing = [r for r in repairs if r not in body_failed]
        if not_failing:
            raise Stop("stop", "repairs의 테스트가 이번 실행에서 본문 실패가 아님. 고칠 테스트는 본문에서 실패하고 있어야 함",
                       tests=not_failing, record=record)
    known = set(state["baseline"]["broken"]) - set(repairs)
    known_failed = sorted(c[0] for c in cases if c[0] in known and c[1] in ("failure", "error"))
    cases = [c for c in cases if c[0] not in known]  # 원래 깨져 있던 것은 이 할 일의 실패로 치지 않는다
    kinds = [c[1] for c in cases]
    if "error" in kinds:
        raise Stop("stop", "테스트를 읽어 들이는 단계나 준비 단계에서 오류가 남. 테스트 본문에서 실패해야 함", record=record)
    if kinds and all(k == "skipped" for k in kinds):
        raise Stop("stop", "고른 테스트가 전부 건너뜀", record=record)
    failed = [c for c in cases if c[1] == "failure"]
    if not failed:
        extra = {"known_failed": known_failed} if known_failed else {}
        raise Stop("stop", "실패한 테스트가 없음. 구현 전에는 실패해야 함", record=record, **extra)
    setup = [c[0] for c in failed if c[2].startswith(SETUP_ERRORS)]
    if setup:
        raise Stop("stop", "가져오기나 문법 오류로 실패함. 준비 단계 오류는 실패 확인으로 인정하지 않음",
                   tests=setup, record=record)
    old = state["tasks"].get(task["id"], {})
    history = list(old.get("red_history") or [])
    if old.get("red"):  # 앞 실패 확인 기록은 바꾸지 않고 끝에 옮긴다
        history.append(old["red"])
    new = {"red": {
        "ok": True, "head": git(ctx.repo, "rev-parse", "HEAD").strip(),
        "test_fp": test_fingerprint(ctx, task["check_args"]),
        "failed": sorted(c[0] for c in failed), "record": record, "at": now(),
    }, "red_history": history}
    if repairs:  # 없으면 칸을 만들지 않는다(기존 기록 모양 유지)
        new["red"]["repairs"] = repairs
    if "setup_fixes" in old:  # 앞 준비 데이터 정정은 기록으로만 남는다(새 실패 확인의 근거가 아님)
        new["setup_fixes"] = old["setup_fixes"]
    state["tasks"][task["id"]] = new
    save_json(ctx.state_path, state)
    return {"verdict": "ok", "failed": sorted(c[0] for c in failed), "record": record,
            "summary": "실패 확인 됨. 본문에서 실패한 테스트 %d개" % len(failed)}


def check_green(ctx, state, task):
    entry = state["tasks"].get(task["id"], {})
    red = entry.get("red")
    if not red or not red.get("ok"):
        raise Stop("stop", "이 할 일은 실패 확인 기록이 없음. 실패 확인을 먼저 받아야 함")
    if git(ctx.repo, "rev-parse", "HEAD").strip() != red["head"]:
        raise Stop("stop", "실패 확인 뒤에 커밋이 생김. 커밋은 지휘만 하고, 완료 뒤에 함")
    unfinished = unfinished_fixes(entry, red)
    fp = test_fingerprint(ctx, task["check_args"])
    if fp != red["test_fp"]:  # 지금 실패 확인에 기댄 인정된 정정의 마지막 after 지문과 같을 때만 받는다
        last = last_accepted_fp(entry, red)
        if unfinished or last is None or last != fp:
            raise Stop("stop", "실패 확인 뒤에 테스트가 바뀜. 테스트 정정 규칙대로 구현을 빼 두고 실패 확인부터 다시")
    elif unfinished:
        raise Stop("stop", "끝나지 않은 준비 데이터 정정(before)이 있음. after를 먼저 끝내거나 변경을 되돌려야 함")
    outside = outside_allowed(changed(ctx), task["allowed_files"])
    if outside:
        raise Stop("stop", "바꿔도 되는 파일 밖을 고침", outside=outside)
    cases, rec_task = run_check(ctx, task["id"] + "-green-task", task["check_args"])
    result = {c[0]: c[1] for c in cases}
    still = [t for t in red["failed"] if result.get(t) != "passed"]
    if still:
        raise Stop("stop", "실패 확인 때 실패했던 테스트가 아직 통과하지 않음", tests=still, record=rec_task)
    cases, rec_full = run_check(ctx, task["id"] + "-green-full", ctx.contract["full_args"])
    now_broken = set(broken_ids(cases))
    known = known_broken(state, task["id"])  # 고친 테스트는 다시 깨지면 새로 깨진 것이다
    new_broken = sorted(now_broken - known)
    if new_broken:
        raise Stop("stop", "새로 깨진 테스트가 있음", new_broken=new_broken, record=rec_full)
    snap, paths, _ = snapshot(ctx)
    outside = outside_allowed(paths, task["allowed_files"])
    if outside:
        raise Stop("stop", "검사 중에 바꿔도 되는 파일 밖이 바뀜", outside=outside)
    entry["green"] = {"ok": True, "snapshot": snap, "paths": paths, "records": [rec_task, rec_full], "at": now()}
    entry.pop("done", None)
    save_json(ctx.state_path, state)
    still_known = len(now_broken & known)
    summary = "통과 확인 됨. 새로 깨진 것 없음"
    if still_known:
        summary += ", 원래 깨져 있던 것 %d건" % still_known
    return {"verdict": "ok", "summary": summary, "paths": paths, "records": [rec_task, rec_full]}


def cmd_check(ctx, args):
    state, task = ctx.state(), ctx.task(args.task)
    return (check_red if args.phase == "red" else check_green)(ctx, state, task)


def cmd_done(ctx, args):
    state, task = ctx.state(), ctx.task(args.task)
    entry = state["tasks"].get(task["id"], {})
    green = entry.get("green")
    if not green or not green.get("ok"):
        raise Stop("stop", "이 할 일은 통과 확인 기록이 없음")
    snap, paths, head = snapshot(ctx)
    if snap != green["snapshot"]:
        raise Stop("stop", "통과 확인 뒤에 코드가 바뀜. 통과 확인부터 다시",
                   added_after=sorted(set(paths) - set(green["paths"])))
    unstaged = set(git(ctx.repo, "diff", "--name-only", "-z", "--no-renames").split("\0"))
    unstaged |= set(git(ctx.repo, "ls-files", "-z", "--others", "--exclude-standard").split("\0"))
    not_staged = [p for p in paths if p in unstaged]
    if not_staged:
        raise Stop("stop", "통과한 파일 가운데 커밋에 올리지 않은 것이 있음", not_staged=not_staged)
    entry["done"] = {"at": now(), "head": head, "paths": paths}
    save_json(ctx.state_path, state)
    if subprocess.run(["git", "check-ignore", "-q", ctx.work_rel + "/INDEX.md"], cwd=ctx.repo).returncode == 0:
        return {"verdict": "ok", "add": [],
                "summary": "완료로 표시함. 이 저장소는 작업 폴더가 git 제외라 올리지 않음. 그대로 커밋하면 됨"}
    return {"verdict": "ok", "add": [ctx.work_rel],
            "summary": "완료로 표시함. 작업 폴더의 기록을 올린 뒤 커밋하면 됨"}


def current_fixes(entry, red):
    """지금 실패 확인에 기댄 준비 데이터 정정 (setup_fixes 안의 순번, 항목) 목록.
    앞 실패 확인에 기댄 항목은 끝났든 아니든 기록으로만 남고 판정에 쓰지 않는다."""
    return [(i, f) for i, f in enumerate(entry.get("setup_fixes") or []) if f.get("red_record") == red["record"]]


def unfinished_fixes(entry, red):
    """끝나지 않은 before: 지금 실패 확인에 기댄 항목 가운데 after가 없는 것."""
    return [(i, f) for i, f in current_fixes(entry, red) if "after" not in f]


def last_accepted_fp(entry, red):
    """지금 실패 확인에 기댄 인정된 정정 가운데 마지막의 after 지문. 없으면 None."""
    accepted = [f for _, f in current_fixes(entry, red) if "after" in f]
    return accepted[-1]["after"]["test_fingerprint"] if accepted else None


def setup_fix_before(ctx, state, task, entry, red, select):
    """고치기 전의 실패를 남긴다. 조건이 어긋나면 테스트를 돌리지 않거나, 돌린 뒤 멈춘다."""
    if unfinished_fixes(entry, red):
        raise Stop("stop", "끝나지 않은 준비 데이터 정정(before)이 있음. after를 먼저 끝내거나 변경을 되돌려야 함")
    head = git(ctx.repo, "rev-parse", "HEAD").strip()
    if head != red["head"]:
        raise Stop("stop", "실패 확인 뒤에 커밋이 생김. 커밋은 지휘만 하고, 완료 뒤에 함")
    last_fp = last_accepted_fp(entry, red) or red["test_fp"]
    if test_fingerprint(ctx, task["check_args"]) != last_fp:
        raise Stop("stop", "테스트 쪽 파일이 이미 바뀌어 있음. 고치기 전의 실패를 남길 수 없으므로 테스트 정정 규칙대로")
    outside, tree = outside_files(ctx), test_tree(ctx)
    run_args = list(select) if select else list(task["check_args"])
    cases, record = run_check(ctx, task["id"] + "-setup-before", run_args)
    known = set(state["baseline"]["broken"])
    mine = [c for c in cases if c[0] not in known]  # 원래 깨져 있던 것은 세지 않는다
    if not any(c[1] in ("failure", "error") for c in mine):
        raise Stop("stop", "고른 테스트 가운데 실패하거나 오류가 난 것이 없음. 바로잡을 실패가 없음", record=record)
    load = [c[0] for c in mine if is_load_error(c)]
    if load:
        raise Stop("stop", "가져오기나 문법 오류가 남. 준비 데이터가 아니라 코드 문제", tests=load, record=record)
    entry.setdefault("setup_fixes", []).append({"red_record": red["record"], "before": {
        "args": run_args, "tests": {c[0]: c[1] for c in cases}, "outside": outside, "test_tree": tree,
        "record": record, "head": head, "at": now(),
    }})
    save_json(ctx.state_path, state)
    broken = broken_ids(mine)
    return {"verdict": "ok", "broken": broken, "record": record,
            "summary": "고치기 전의 실패를 남김. 실패하거나 오류가 난 테스트 %d개" % len(broken)}


def setup_fix_after(ctx, state, task, entry, red):
    """끝나지 않은 before의 인자로 같은 테스트를 다시 돌려, 세 인정 조건을 모두 만족할 때만 인정한다."""
    unfinished = unfinished_fixes(entry, red)
    if not unfinished:
        raise Stop("stop", "지금 실패 확인에 기댄 끝나지 않은 준비 데이터 정정(before)이 없음. before를 먼저 돌려야 함")
    index, item = unfinished[-1]
    before = item["before"]
    if git(ctx.repo, "rev-parse", "HEAD").strip() != before["head"]:
        raise Stop("stop", "before 뒤에 커밋이 생김")
    outside = outside_files(ctx)
    differ = sorted(p for p in set(outside) | set(before["outside"]) if outside.get(p) != before["outside"].get(p))
    if differ:
        raise Stop("stop", "before 뒤에 test_globs 밖의 파일이 바뀜. 준비 데이터만 고쳐야 함", outside=differ)
    tree = test_tree(ctx)
    if tree == before["test_tree"]:
        raise Stop("stop", "before 뒤에 바뀐 테스트 쪽 파일이 없음")
    fp = test_fingerprint(ctx, task["check_args"])
    cases, record = run_check(ctx, task["id"] + "-setup-after", before["args"])
    old, result = before["tests"], {c[0]: c[1] for c in cases}
    known = set(state["baseline"]["broken"])
    bad = {
        "added": sorted(set(result) - set(old)),
        "removed": sorted(set(old) - set(result)),
        "still_failing": sorted(t for t, k in old.items() if k in ("failure", "error") and t not in known
                                and t in result and result[t] != "passed"),
        "regressed": sorted(t for t, k in old.items() if k == "passed" and t not in known
                            and result.get(t) in ("failure", "error", "skipped")),
    }
    if any(bad.values()):
        raise Stop("stop", "준비 데이터 정정으로 인정하지 않음 (고른 테스트 목록이 다르거나, 실패가 남았거나, 나빠진 테스트가 있음)",
                   record=record, **bad)
    files = sorted(p for p in git(ctx.repo, "diff", "--name-only", "-z", "--no-renames",
                                  before["test_tree"], tree).split("\0") if p)
    diff = "logs/%s-setup-fix-%d.diff.log" % (task["id"], index + 1)
    r = subprocess.run(["git", "diff", "--no-color", "--no-ext-diff", "--no-renames", before["test_tree"], tree],
                       cwd=ctx.repo, capture_output=True)
    if r.returncode != 0:
        raise Stop("stop", "git 명령이 실패함: git diff", record=record)
    with open(os.path.join(ctx.work, diff), "wb") as f:  # 바이트 그대로 (UTF-8이 아닌 파일도)
        f.write(r.stdout)
    item["after"] = {"test_fingerprint": fp, "test_tree": tree, "record": record, "diff": diff,
                     "changed": files, "at": now()}
    save_json(ctx.state_path, state)
    return {"verdict": "ok", "changed": files, "diff": diff, "record": record,
            "summary": "준비 데이터 정정 인정. 바뀐 테스트 쪽 파일 %d개. 검토자에게 변경 기록을 보여야 함" % len(files)}


BASELINE_DIFF = "logs/baseline-setup-fix.diff.log"


def baseline_before_cases(ctx, base_rec):
    """고치기 전 테스트 목록 {이름: 결과}. 바탕 검사 기록의 cases가 있으면 그것을, 없으면 그 기록의 보고서를
    run_check와 같은 해석기로 읽는다. 읽은 수와 깨진 이름이 기록과 다르면 멈춘다."""
    unreadable = Stop("stop", "바탕 검사 기록에서 고치기 전 테스트 목록을 읽을 수 없음")
    if "cases" in base_rec:
        cases = base_rec["cases"]
        if not isinstance(cases, list) or not all(
                isinstance(c, list) and len(c) == 2 and isinstance(c[0], str) and c[1] in RANK for c in cases):
            raise unreadable
        return {c[0]: c[1] for c in cases}
    report, runner = base_rec.get("report"), base_rec.get("runner")
    if not isinstance(report, str) or not report or runner not in RUNNERS:
        raise unreadable
    path = os.path.join(ctx.work, report)
    if not os.path.exists(path):
        raise Stop("stop", "바탕 검사 기록에 테스트 목록이 없고 그 보고서도 없음: " + report)
    try:
        cases = read_report(ctx, runner, path)
    except (OSError, ValueError, ET.ParseError, subprocess.TimeoutExpired):
        raise Stop("stop", "바탕 검사 기록의 보고서를 읽을 수 없음: " + report)
    if len(cases) != base_rec.get("total") or broken_ids(cases) != sorted(base_rec.get("broken") or []):
        raise Stop("stop", "바탕 검사 보고서에서 읽은 테스트 수나 깨진 이름이 기록과 다름: " + report)
    return {c[0]: c[1] for c in cases}


def blob_ids(ctx, head, paths):
    """경로마다 head 커밋에서의 git blob ID. 그 커밋에 없는(지운) 파일은 None."""
    found = {}
    for p in paths:
        r = subprocess.run(["git", "rev-parse", "--verify", "--quiet", "%s:%s" % (head, p)],
                           cwd=ctx.repo, capture_output=True, text=True)
        found[p] = r.stdout.strip() if r.returncode == 0 else None
    return found


def setup_fix_baseline(ctx):
    """바탕 검사의 준비 데이터 정정. 조건은 모두 run_check 앞에서 보고, 멈추면 state.json은 바뀌지 않는다."""
    state = ctx.state()
    base = state["baseline"]
    if state.get("tasks"):
        raise Stop("stop", "할 일 기록이 이미 있음. 바탕 검사의 정정은 할 일 기록이 없을 때만 함 (할 일의 setup-fix로)")
    if "setup_fix" in base:
        raise Stop("stop", "이 작업에서 바탕 검사의 준비 데이터 정정을 이미 인정받았음 (한 작업에 한 번)")
    known = sorted(base.get("broken") or [])
    if not known:
        raise Stop("stop", "바탕 검사에서 원래 깨져 있던 테스트가 없음. 바로잡을 실패가 없음")
    dirty = changed(ctx)
    if dirty:
        raise Stop("stop", "작업 폴더 밖에 커밋되지 않은 변경이 있음. 고친 것을 커밋한 뒤 돌려야 함", dirty=dirty)
    head = git(ctx.repo, "rev-parse", "HEAD").strip()
    if not is_ancestor(ctx.repo, base["head"], head):
        raise Stop("stop", "바탕 검사 커밋이 지금 커밋의 조상이 아님 (바탕 검사 커밋에서 이어지지 않음)")
    files = committed_since(ctx, base["head"])
    outside = [p for p in files if not is_test_file(ctx, p)]
    if outside:
        raise Stop("stop", "바탕 검사 뒤에 test_globs 밖의 파일이 바뀜. 준비 데이터만 고쳐야 함", outside=outside)
    if not files:
        raise Stop("stop", "바탕 검사 뒤에 커밋으로 바뀐 테스트 쪽 파일이 없음")
    base_rec = load_json(os.path.join(ctx.work, base["record"]), "바탕 검사 기록")
    before = baseline_before_cases(ctx, base_rec)
    if not isinstance(base_rec.get("args"), list):
        raise Stop("stop", "바탕 검사 기록에 검사 인자(args)가 없음")
    cases, record = run_check(ctx, "baseline-setup-fix", base_rec["args"])
    if changed(ctx) or git(ctx.repo, "rev-parse", "HEAD").strip() != head:
        raise Stop("stop", "검사하는 동안 파일이나 커밋이 바뀜", record=record)
    result = {c[0]: c[1] for c in cases}
    bad = {
        "added": sorted(set(result) - set(before)),
        "removed": sorted(set(before) - set(result)),
        "still_failing": sorted(t for t in known if t in result and result[t] != "passed"),
        "regressed": sorted(t for t, k in before.items() if t not in known and t in result
                            and RANK[result[t]] > RANK[k]),
    }
    if any(bad.values()):
        raise Stop("stop", "바탕 검사의 준비 데이터 정정으로 인정하지 않음 (테스트 목록이 다르거나, 원래 깨져 있던 것이 "
                           "통과하지 않았거나, 나빠진 테스트가 있음)", record=record, **bad)
    r = subprocess.run(["git", "--literal-pathspecs", "diff", "--no-color", "--no-ext-diff", "--no-renames",
                        base["head"], head, "--", *files], cwd=ctx.repo, capture_output=True)
    if r.returncode != 0:
        raise Stop("stop", "git 명령이 실패함: git diff", record=record)
    with open(os.path.join(ctx.work, BASELINE_DIFF), "wb") as f:  # 바이트 그대로 (UTF-8이 아닌 파일도)
        f.write(r.stdout)
    base["setup_fix"] = {"record": record, "head": head, "files": blob_ids(ctx, head, files), "fixed": known,
                         "diff": BASELINE_DIFF, "at": now()}
    save_json(ctx.state_path, state)
    return {"verdict": "ok", "fixed": known, "changed": files, "diff": BASELINE_DIFF, "record": record,
            "baseline_record": base["record"],
            "summary": "바탕 검사 준비 데이터 정정 인정. 원래 깨져 있던 것 %d건 모두 통과, 바뀐 파일 %d개. "
                       "검토자에게 변경 기록을 보여야 함" % (len(known), len(files))}


def cmd_setup_fix(ctx, args):
    """준비 데이터 정정. 멈추면 state.json은 바뀌지 않는다."""
    if args.baseline:
        if args.task is not None or args.phase is not None or args.select:
            raise Stop("stop", "--baseline은 --task, --phase, 테스트 고르는 인자와 함께 줄 수 없음")
        return setup_fix_baseline(ctx)
    if args.task is None or args.phase is None:
        raise Stop("stop", "setup-fix에는 --task와 --phase가 있어야 함 (바탕 검사의 정정은 --baseline)")
    state, task = ctx.state(), ctx.task(args.task)
    entry = state["tasks"].get(task["id"], {})
    red = entry.get("red")
    if not red or not red.get("ok"):
        raise Stop("stop", "이 할 일은 실패 확인 기록이 없음. 준비 데이터 정정은 실패 확인 뒤에만 함")
    if args.phase == "before":
        return setup_fix_before(ctx, state, task, entry, red, args.select)
    if args.select:
        raise Stop("stop", "after는 테스트 고르는 인자를 받지 않음. before의 인자를 그대로 씀")
    return setup_fix_after(ctx, state, task, entry, red)


RECORD_FILES = ("INDEX.md", "state.json")
RECORD_DIRS = ("checks/", "logs/")
RECORD_GLOBS = ("eval-*.md", "review-*.md")


def is_record(ctx, path):
    """작업 폴더의 관리 기록인가. 설명서(spec.md), 할 일 목록, 할 일 본문은 관리 기록이 아니다."""
    if not path.startswith(ctx.work_rel + "/"):
        return False
    rel = path[len(ctx.work_rel) + 1:]
    return rel in RECORD_FILES or rel.startswith(RECORD_DIRS) or (
        "/" not in rel and any(fnmatch.fnmatch(rel, g) for g in RECORD_GLOBS))


def is_ancestor(repo, older, newer):
    return subprocess.run(["git", "merge-base", "--is-ancestor", older, newer],
                          cwd=repo, capture_output=True).returncode == 0


def eval_target(ctx):
    """평가 대상 커밋(40자): 작업 폴더 바로 아래의 eval-*.md를 마지막으로 바꾼 커밋의 첫 부모. 없으면 None.

    커밋된 것만 본다 (HEAD의 기록). 작업 이름에 든 글자는 글롭으로 읽히지 않게 역슬래시로 막고,
    :(glob)에서는 *가 /를 넘지 않으므로 작업 폴더 바로 아래의 파일만 잡힌다.
    """
    literal = "".join("\\" + c if c in "\\*?[" else c for c in ctx.work_rel)
    commit = git(ctx.repo, "rev-list", "-1", "HEAD", "--", ":(glob)" + literal + "/eval-*.md").strip()
    if not commit:
        return None
    parent = subprocess.run(["git", "rev-parse", "--verify", "--quiet", commit + "^1^{commit}"],
                            cwd=ctx.repo, capture_output=True, text=True).stdout.strip()
    return parent or None


def cmd_review(ctx, args):
    """검수 검사. 오래 걸리는 전체 검사는 다른 조건을 모두 본 뒤에 돌린다."""
    state = ctx.state()
    tasks = load_json(os.path.join(ctx.work, "tasks.json"), "할 일 목록").get("tasks", [])
    out = git(ctx.repo, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all")
    dirty = sorted(p for p in {e[3:] for e in out.split("\0") if len(e) > 3} if not is_record(ctx, p))
    if dirty:  # 작업 폴더의 설명서와 할 일 목록도 커밋돼 있어야 한다
        raise Stop("stop", "커밋되지 않은 변경이 있음. 검수는 커밋된 것으로만 함", dirty=dirty)
    if not tasks:
        raise Stop("stop", "할 일 목록이 비어 있음")
    not_done = [t.get("id") for t in tasks if not state["tasks"].get(t.get("id"), {}).get("done")]
    if not_done:
        raise Stop("stop", "끝나지 않은 할 일이 있음", tasks=not_done)
    base = state["baseline"]["head"]
    given = args.since
    if given is None:  # 주지 않았으면 평가 기록 커밋에서 정한다
        given = eval_target(ctx)
        if given is None:
            raise Stop("stop", "평가 대상 커밋을 정할 수 없음 (커밋된 평가 기록 eval-*.md가 없거나 "
                               "그 커밋에 부모가 없음). `--since`로 줘야 함")
    since = "" if given.startswith("-") else subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", given + "^{commit}"],
        cwd=ctx.repo, capture_output=True, text=True).stdout.strip()
    if not since:
        raise Stop("stop", "평가 대상 커밋을 찾을 수 없음: " + given)
    if not is_ancestor(ctx.repo, base, since) or not is_ancestor(ctx.repo, since, "HEAD"):
        raise Stop("stop", "바탕 검사 커밋 → 평가 대상 커밋 → 지금 커밋으로 이어지지 않음")
    after = git(ctx.repo, "diff", "--name-only", "-z", "--no-renames", since, "HEAD").split("\0")
    after = sorted(p for p in after if p and not is_record(ctx, p))
    if after:
        raise Stop("stop", "평가 뒤에 바뀐 것이 있음. 평가부터 다시", changed=after)
    paths = git(ctx.repo, "diff", "--name-only", "-z", "--no-renames", base, "HEAD").split("\0")
    paths = sorted(p for p in paths if p and not p.startswith(ctx.work_rel + "/"))
    outside = outside_allowed(paths, [a for t in tasks for a in t.get("allowed_files", [])])
    if outside:
        raise Stop("stop", "바탕 검사 뒤에 할 일들의 허락된 파일 밖이 바뀜", outside=outside)
    head = git(ctx.repo, "rev-parse", "HEAD").strip()
    cases, record = run_check(ctx, "review-full", ctx.contract["full_args"])
    if changed(ctx) or git(ctx.repo, "rev-parse", "HEAD").strip() != head:
        raise Stop("stop", "검사하는 동안 파일이나 커밋이 바뀜", record=record)
    known = known_broken(state)  # 고친 테스트는 다시 깨지면 새로 깨진 것이다
    now_broken = set(broken_ids(cases))
    new_broken = sorted(now_broken - known)
    if new_broken:
        raise Stop("stop", "새로 깨진 테스트가 있음", new_broken=new_broken, record=record)
    result = {c[0]: c[1] for c in cases}
    proof = {t["id"]: state["tasks"][t["id"]]["red"]["failed"] for t in tasks}
    not_passing = {k: [x for x in v if result.get(x) != "passed"] for k, v in proof.items()}
    not_passing = {k: v for k, v in not_passing.items() if v}
    if not_passing:  # 건너뜀이나 사라짐도 통과가 아니다
        raise Stop("stop", "할 일의 테스트가 마지막 검사에서 통과하지 않음", tests=not_passing, record=record)
    before = load_json(os.path.join(ctx.work, state["baseline"]["record"]), "바탕 검사 기록")
    counts = {"baseline": {"total": before["total"], "skipped": before["counts"]["skipped"]},
              "now": {"total": len(cases), "skipped": sum(1 for c in cases if c[1] == "skipped")}}
    state["review"] = {"base": base, "since": since, "head": head, "record": record, "at": now()}
    save_json(ctx.state_path, state)
    summary = "검수 검사 통과. 할 일 %d개 모두 완료, 평가 뒤 바뀐 것 없음, 바뀐 파일 %d개 모두 허락된 파일 안, 새로 깨진 것 없음" % (
        len(tasks), len(paths))
    if now_broken & known:
        summary += ", 원래 깨져 있던 것 %d건" % len(now_broken & known)
    return {"verdict": "ok", "summary": summary, "base": base, "since": since, "head": head, "paths": paths,
            "record": record, "baseline_record": state["baseline"]["record"], "tests": counts,
            "still_broken": sorted(now_broken & known),
            "tasks": {t["id"]: {"criteria": t.get("criteria", []), "tests": proof[t["id"]]} for t in tasks}}


def cmd_changes(ctx, args):
    """평가가 읽을 변경 기록: 시작 커밋부터 지금 커밋까지 작업 폴더 밖에서 바뀐 것을 logs/에 쓴다.

    검사를 돌리지 않고, state.json과 checks/를 만들거나 고치지 않는다. 멈출 때는 변경 기록 파일을 쓰지 않는다.
    """
    base = ctx.state()["baseline"]["head"]
    problem = logs_not_ignored(ctx)
    if problem:
        raise Stop("stop", problem)
    dirty = changed(ctx)
    if dirty:
        raise Stop("stop", "작업 폴더 밖에 커밋되지 않은 변경이 있음. 변경 기록은 커밋된 것으로만 씀", dirty=dirty)
    head = git(ctx.repo, "rev-parse", "HEAD").strip()
    if not is_ancestor(ctx.repo, base, head):
        raise Stop("stop", "바탕 검사 커밋이 지금 커밋의 조상이 아님 (바탕 검사 커밋에서 이어지지 않음)")
    paths = committed_since(ctx, base)
    body = b""
    if paths:  # 경로가 없으면 빈 파일 (경로 없이 부르면 작업 폴더의 변경까지 나온다)
        r = subprocess.run(["git", "--literal-pathspecs", "diff", "--no-color", "--no-ext-diff", "--no-renames",
                            base, head, "--", *paths], cwd=ctx.repo, capture_output=True)
        if r.returncode != 0:
            raise Stop("stop", "git 명령이 실패함: git diff")
        body = r.stdout
    diff = "logs/changes-%s.diff.log" % head[:12]
    os.makedirs(os.path.join(ctx.work, "logs"), exist_ok=True)
    with open(os.path.join(ctx.work, diff), "wb") as f:  # 바이트 그대로 (UTF-8이 아닌 파일도)
        f.write(body)
    return {"verdict": "ok", "base": base, "head": head, "paths": paths, "diff": diff,
            "summary": "시작 커밋부터 지금 커밋까지 작업 폴더 밖에서 바뀐 파일 %d개. 변경 기록: %s" % (len(paths), diff)}


# --- 필요 권한 목록 ---
STAGES = {"plan": "계획 단계", "dev": "개발 단계를 시작할 때", "eval": "평가 단계", "review": "검수 단계"}
# 부를 때 정해지는 값의 자리. 목록은 검사 기록에 기대지 않으므로 브랜치와 커밋 메시지를 스스로 정하지 않는다
# (--commit-message, 계획 단계의 --branch로 값을 받으면 자리 대신 그 값을 낸다)
BRANCH_SLOT = "<작업 브랜치>"
COMMIT_MESSAGE_SLOT = "<커밋 메시지>"
# 작업 이름과 할 일 번호에 들면 안 되는 글자. 경로를 가르는 글자와, git add가 여러 폴더로 푸는 글롭 글자
WORK_NAME_BAD_CHARS = "/\\*?["
# 실행 항목의 안쪽 칸. 목록이 구조로 낸 파이프와 리디렉션(부분 명령들, 받는 파일)을 담고, 출력하지 않는다
SHAPE = "_shape"
# 쓰기 항목의 안쪽 칸. 하네스가 스스로 낸 작업 폴더 쓰기(need_write가 만든 것)에만 붙고, 출력하지 않는다.
# 할 일 목록의 값(allowed_files)으로 만든 항목에는 어떤 경로를 적어도 붙지 않는다 (값이 아니라 만든 곳이 정한다)
OWN_WORK_WRITE = "_own_work_write"
# 출력하지 않는 안쪽 칸들
INNER_KEYS = (SHAPE, OWN_WORK_WRITE)


def is_one_folder_name(name):
    """작업 이름이나 할 일 번호가 이름 하나인가 (작업 이름은 폴더 이름, 할 일 번호는 변경 기록의 파일 이름에 든다).

    아니면 목록의 대상이 그 작업 폴더 밖(위 폴더, 다른 작업 폴더)이나 그 작업 폴더의 logs 밖을 가리킨다.
    """
    return name not in ("", ".", "..") and not any(c in name for c in WORK_NAME_BAD_CHARS)


def need_write(ctx, name, why):
    """지휘가 작업 폴더의 파일을 쓰는 것 하나. 대상은 저장소 기준 경로다.

    name은 이 프로그램이 적은 글자다 (할 일 목록의 값을 넣지 않는다). 그래서 안쪽 칸(OWN_WORK_WRITE)을 붙여,
    글롭이 든 이름(tasks/*.md 등)도 규칙으로 내게 한다. 안쪽 칸은 출력하지 않는다.
    """
    return {"who": "conductor", "kind": "write", "target": ctx.work_rel + "/" + name, "why": why,
            OWN_WORK_WRITE: True}


def need_run(command, why, who="conductor"):
    """명령 실행 하나. 대상은 명령의 문자열 목록이다."""
    return {"who": who, "kind": "run", "target": list(command), "why": why}


def need_piped(parts, why, into=None):
    """파이프로 이은 명령 하나(부분 명령의 목록). into가 있으면 출력을 그 파일(저장소 기준 경로)로 받는다.

    대상은 낱말 "|"와 ">"가 든 목록 하나다. 이 낱말은 값으로 들어온 "|", ">"와 글자가 같아 대상만으로는
    가를 수 없으므로, 부분 명령들과 받는 파일을 안쪽 칸(SHAPE)에 따로 둔다. 안쪽 칸은 출력하지 않는다.
    """
    command = []
    for part in parts:
        command += (["|"] if command else []) + list(part)
    if into is not None:
        command += [">", into]
    entry = need_run(command, why)
    entry[SHAPE] = ([list(part) for part in parts], into)
    return entry


def need_agent(name, why):
    """보조 AI 부르기 하나. 부르는 쪽은 지휘이고, 대상은 부를 보조 AI의 이름이다."""
    return {"who": "conductor", "kind": "agent", "target": name, "why": why}


def hb_call(ctx, args, name, *rest):
    """이 프로그램을 부르는 명령. 파이썬과 프로그램의 경로는 지금 돌고 있는 것 그대로다."""
    return [sys.executable, os.path.abspath(__file__), "--repo", ctx.repo, name, "--work", args.work, *rest]


def needs_plan(ctx, args):
    return [
        need_write(ctx, "spec.md", "설명서를 씀"),
        need_write(ctx, "INDEX.md", "진행표에 상태와 승인 기록을 적음"),
        need_write(ctx, "tasks.json", "할 일 목록을 씀"),
        need_write(ctx, "tasks/*.md", "할 일 본문을 씀"),
        need_run(["git", "switch", "-c", args.branch or BRANCH_SLOT], "지금 있는 브랜치에서 작업 브랜치를 만듦"),
        need_run(["git", "add", ctx.work_rel], "작업 폴더의 파일만 올림"),
        need_run(["git", "commit", "-m", args.commit_message or COMMIT_MESSAGE_SLOT], "작업 폴더의 첫 커밋"),
        need_run(hb_call(ctx, args, "preflight"), "개발할 환경을 확인함 (검사를 돌리지 않음)"),
    ]


def needs_dev(ctx, args):
    if args.task is not None:  # 빈 글도 할 일 목록을 달라고 부른 것이다 (없는 번호로 멈춘다)
        return needs_task(ctx, args)
    return [
        need_run(["git", "status"], "작업 브랜치에 있는지와 지금 변경 상태를 봄"),
        need_run(hb_call(ctx, args, "preflight"), "바탕 검사 전의 시작 전 검증 (검사를 돌리지 않음)"),
        need_run(hb_call(ctx, args, "baseline"), "바탕 검사 (작업마다 한 번, 전체 검사를 돌림)"),
        need_write(ctx, "INDEX.md", "바탕 검사의 summary를 진행표에 적음"),
    ]


def word_fault(word):
    """명령의 낱말이나 경로로 받을 수 없으면 그 이유, 받을 수 있으면(비어 있지 않은 문자열이면) None."""
    if not isinstance(word, str):
        return "문자열이 아님"
    return None if word else "비어 있음"


def aux_commands(ctx):
    """검사 계약의 부가 검사 명령들(선택 항목 aux). 프로그램이 돌리지 않고 목록에만 낸다.

    명령의 목록이고 명령마다 비어 있지 않은 문자열의 목록이어야 한다. 틀리면 틀린 자리를 적어 멈춘다.
    이 확인은 할 일별 목록에서만 한다. 다른 명령은 aux를 읽지 않으므로 판정이 달라지지 않는다.
    """
    if "aux" not in ctx.contract:
        return []
    aux = ctx.contract["aux"]
    if not isinstance(aux, list):
        raise Stop("stop", "검사 계약의 aux가 명령의 목록이 아님")
    wrong = []
    for n, command in enumerate(aux, 1):
        if not isinstance(command, list):
            wrong.append("%d번째 명령이 낱말의 목록이 아님" % n)
        elif not command:
            wrong.append("%d번째 명령이 비어 있음" % n)
        else:
            wrong += ["%d번째 명령의 %d번째 낱말이 %s" % (n, m, word_fault(word))
                      for m, word in enumerate(command, 1) if word_fault(word)]
    if wrong:
        raise Stop("stop", "검사 계약의 aux 모양이 틀림: " + ", ".join(wrong))
    return aux


def task_file_fault(ctx, path):
    """구현자가 고칠 파일로 받을 수 없는 경로면 그 이유, 받을 수 있으면 None.

    저장소 안이고 작업 폴더, 작업 폴더를 품은 윗폴더, .git 폴더가 아닌, 정리된 꼴의 저장소 기준 경로만 받는다
    (./, //, 끝의 /, 가운데 ..이 없는 것). 윗폴더를 받으면 그 쓰기와 올리기가 작업 폴더를 통째로 담는다.
    통과 확인이 git이 내는 정리된 경로와 견주므로, 정리되지 않은 경로는 실제 파일과 맞지 않는다.
    글롭 글자는 글자 그대로 두고, 글롭이 덮는 범위는 여기서 가리지 않는다.
    """
    fault = word_fault(path)
    if fault:
        return fault
    norm = os.path.normpath(path).replace(os.sep, "/")
    if path.startswith("-"):
        return "-로 시작함 (git이 옵션으로 읽음)"
    if path.startswith(":"):
        return ":로 시작함 (git이 경로 지정 문법으로 읽음)"
    if path.startswith("/") or os.path.isabs(path) or norm == ".." or norm.startswith("../"):
        return "저장소 밖을 가리킴"
    if norm == ".":
        return "저장소 전체를 가리킴"
    if ctx.work_rel.startswith(norm + "/"):
        return "작업 폴더를 품은 폴더를 가리킴 (구현자는 작업 폴더를 고치지 않음)"
    if norm == ctx.work_rel or norm.startswith(ctx.work_rel + "/"):
        return "작업 폴더 안을 가리킴 (구현자는 작업 폴더를 고치지 않음)"
    if norm == ".git" or norm.startswith(".git/"):
        return ".git 폴더를 가리킴 (git이 쓰고 실행하는 곳이라 구현자가 고치지 않음)"
    if path != norm:
        return "정리된 꼴이 아님 (정리하면 %s)" % norm
    return None


def task_words(ctx, task, key):
    """할 일의 allowed_files나 check_args. 틀리면 몇 번째가 왜 틀렸는지 적어 멈춘다.

    할 일 목록은 AI가 쓰는 파일이고 이 목록이 허용 규칙의 바탕이라, 글자 그대로 옮기기 전에 모양을 본다.
    빈 목록도 멈춘다: 파일이 없으면 올리기와 커밋의 범위가 사라지고, 테스트 인자가 없으면 테스트 명령이 전체 검사가 된다.
    check_args의 원소는 경로가 아닐 수 있어(-k, tests/x.py::test_y) 비어 있지 않은 문자열인지만 본다.
    이 확인은 할 일별 목록에서만 한다. 다른 명령은 여기를 지나지 않으므로 판정이 달라지지 않는다.
    """
    items = task[key]
    if not isinstance(items, list):
        raise Stop("stop", "할 일 %s의 %s가 목록이 아님" % (task["id"], key))
    if not items:
        raise Stop("stop", "할 일 %s의 %s가 비어 있음" % (task["id"], key))
    faults = [task_file_fault(ctx, item) if key == "allowed_files" else word_fault(item) for item in items]
    wrong = ["%d번째가 %s" % (n, fault) for n, fault in enumerate(faults, 1) if fault]
    if wrong:
        raise Stop("stop", "할 일 %s의 %s 모양이 틀림: %s" % (task["id"], key, ", ".join(wrong)))
    return items


def task_test_command(ctx, task):
    """그 할 일의 테스트만 도는 명령. 검사를 돌릴 때처럼 runner로 가른다 (pytest면 계약의 command를 쓰지 않는다).

    계약의 command를 쓸 때는 낱말마다 비어 있지 않은지 본다 (Ctx는 문자열인지만 본다). 틀리면 틀린 자리를 적어 멈춘다.
    이 확인은 할 일별 목록에서만 한다. 다른 명령은 여기를 지나지 않으므로 판정이 달라지지 않는다.
    """
    if ctx.contract["runner"] == "pytest":
        return [sys.executable, "-m", "pytest", *task["check_args"]]
    command = ctx.contract["command"]
    wrong = ["%d번째 낱말이 %s" % (n, word_fault(word)) for n, word in enumerate(command, 1) if word_fault(word)]
    if wrong:
        raise Stop("stop", "검사 계약의 command 모양이 틀림: " + ", ".join(wrong))
    return [*command, *task["check_args"]]


def needs_task(ctx, args):
    """할 일 하나의 목록. 구현자와 지휘의 것만 있다 (검토자는 읽기만 하므로 항목이 없다).

    그 할 일의 파일은 할 일 목록에 적힌 글자 그대로 낸다 (글롭을 펼치지 않는다).
    """
    task = ctx.task(args.task)
    tid = task["id"]
    if not is_one_folder_name(tid):  # 번호가 변경 기록의 파일 이름에 들어가므로, 아니면 그 경로가 작업 폴더의 logs를 벗어난다
        raise Stop("stop", "할 일 번호가 이름 하나가 아님: " + tid)
    files = task_words(ctx, task, "allowed_files")
    task_words(ctx, task, "check_args")
    aux = aux_commands(ctx)
    commit = need_run(["git", "commit", "-m", args.commit_message or COMMIT_MESSAGE_SLOT, "--", *files, ctx.work_rel],
                      "이 할 일의 파일과 작업 폴더만 커밋함")
    if not args.commit_message:  # 빈 글도 받지 못한 것이다
        commit["missing"] = "commit-message"
    return [
        *[{"who": "implementer", "kind": "write", "target": f, "why": "이 할 일의 바꿔도 되는 파일을 고침"} for f in files],
        need_run(task_test_command(ctx, task), "이 할 일의 테스트만 돌림", "implementer"),
        need_write(ctx, "INDEX.md", "이 할 일의 결과를 진행표에 적음"),
        need_run(hb_call(ctx, args, "preflight", "--task", tid), "검사 전의 시작 전 검증 (검사를 돌리지 않음)"),
        need_run(hb_call(ctx, args, "check", "--task", tid, "--phase", "red"), "실패 확인"),
        need_run(hb_call(ctx, args, "check", "--task", tid, "--phase", "green"), "통과 확인 (전체 검사를 돌림)"),
        need_run(hb_call(ctx, args, "done", "--task", tid), "완료 표시 (통과한 코드가 그대로 올라가 있는지 봄)"),
        need_run(hb_call(ctx, args, "setup-fix", "--task", tid, "--phase", "before"),
                 "준비 데이터 정정: 고치기 전의 실패를 남김"),
        need_run(hb_call(ctx, args, "setup-fix", "--task", tid, "--phase", "after"),
                 "준비 데이터 정정: 같은 인자로 다시 돌려 견줌"),
        need_run(["git", "status"], "지금 변경 상태를 봄 (끊긴 뒤에 이어 갈 때도)"),
        need_run(["git", "log", "-1", "--oneline"], "마지막 커밋을 봄"),
        need_run(["git", "diff", "--cached", "--name-only"], "올려 둔 파일이 이 할 일의 것뿐인지 봄"),
        need_piped([["git", "diff", "HEAD"], ["shasum"]], "검토 앞뒤로 변경 내용이 그대로인지 봄"),
        need_run(["git", "status", "--porcelain"], "검토 앞뒤로 변경 상태가 그대로인지 봄"),
        need_piped([["git", "ls-files", "-o", "--exclude-standard", "-z"], ["xargs", "-0", "shasum"], ["shasum"]],
                   "검토 앞뒤로 git에 없는 새 파일의 내용이 그대로인지 봄"),
        need_piped([["git", "diff", "HEAD", "--", *files]], "검토자에게 줄 변경 기록을 뜸",
                   into="%s/logs/%s-impl-diff.log" % (ctx.work_rel, tid)),
        need_run(["git", "add", *files], "이 할 일의 파일만 올림"),
        need_run(["git", "add", ctx.work_rel], "작업 폴더를 올림"),
        commit,
        *[need_run(command, "부가 검사 (검사 계약의 aux, 프로그램이 돌리지 않는 검증 명령)") for command in aux],
        need_agent("hb:implementer", "구현자를 부름 (테스트 쓰기, 구현, 지적 반영)"),
        need_agent("hb:reviewer", "검토자를 부름 (테스트 읽기, 구현 검토)"),
    ]


def needs_added_tasks_and_commit(ctx, args):
    """평가와 검수가 함께 하는 것: 할 일을 더할 때의 파일 쓰기, 작업 폴더만 올려 커밋하기."""
    return [
        need_write(ctx, "tasks.json", "할 일을 더할 때 할 일 목록에 다음 번호로 더함"),
        need_write(ctx, "tasks/*.md", "할 일을 더할 때 그 할 일의 본문을 씀"),
        need_run(["git", "add", ctx.work_rel], "작업 폴더만 올림"),
        need_run(["git", "commit", "-m", args.commit_message or COMMIT_MESSAGE_SLOT], "작업 폴더만 커밋함"),
    ]


def needs_eval(ctx, args):
    return [
        need_write(ctx, "eval-*.md", "평가 기록을 씀 (번호는 이전 평가 다음 번호)"),
        need_write(ctx, "INDEX.md", "진행표에 평가 번호와 결과를 적음"),
        need_run(["git", "status", "--porcelain"], "작업 폴더 밖의 변경이 없는지 봄 (시작할 때와 마무리 때)"),
        need_run(["git", "rev-parse", "HEAD"], "평가 대상 커밋을 적고 마무리 때 그대로인지 봄"),
        need_run(hb_call(ctx, args, "changes"),
                 "시작 커밋부터 평가 대상 커밋까지 바뀐 것을 logs/의 변경 기록으로 받아 읽음 (작업 폴더는 뺌)"),
    ] + needs_added_tasks_and_commit(ctx, args)


def needs_review(ctx, args):
    return [
        need_write(ctx, "review-*.md", "검수 기록을 씀 (번호는 이전 검수 다음 번호)"),
        need_write(ctx, "INDEX.md", "진행표에 검수 번호와 결과를 적음"),
        need_run(hb_call(ctx, args, "review"),
                 "프로그램 검수 검사 (전체 검사를 다시 돌림. 평가 대상 커밋은 프로그램이 평가 기록 커밋에서 정함)"),
        need_run(["git", "rev-parse", "HEAD"], "대조 앞뒤로 커밋이 그대로인지 봄"),
        need_run(["git", "status", "--porcelain"], "대조 앞뒤로 변경 상태가 그대로인지 봄"),
    ] + needs_added_tasks_and_commit(ctx, args)


NEEDS = {"plan": needs_plan, "dev": needs_dev, "eval": needs_eval, "review": needs_review}


# --- Claude Code 실행 옵션 표기 (--format claude) ---
# 부를 때 정해지는 값의 자리 글자들. 이 글자가 든 명령은 실제로 부를 명령과 글자가 달라 규칙으로 적지 않는다
SLOTS = (BRANCH_SLOT, COMMIT_MESSAGE_SLOT)
# 글자와 숫자 말고, 명령의 낱말에 그대로 적어도 되는 글자
RULE_SAFE_PUNCT = "_-./:=@%+,"
RULE_GLOB_CHARS = "*?["
# 쓰기 경로(gitignore 꼴)에 글자 그대로 적는 글롭 글자. 명령의 낱말 쪽(RULE_GLOB_CHARS)은 그대로 둔다
RULE_PATH_GLOB_CHARS = RULE_GLOB_CHARS + "]"
# 이 글자가 든 쓰기 경로를 규칙으로 내지 않는 이유 (하네스가 스스로 낸 작업 폴더 쓰기는 뺀다. edit_rule)
GLOB_WRITE_REASON = "글롭이 든 쓰기 경로 (폴더 이름에 맞으면 그 아래까지 열림. 파일 이름을 그대로 적는다)"


def rule_word(word):
    """낱말을 Bash(...) 규칙에 적는 글자. 적을 수 없으면 None.

    안전한 글자만 든 낱말은 그대로, 안전한 글자와 빈칸(" ")만 든 낱말은 작은따옴표로 싼다.
    그 밖의 글자(따옴표, 탭, 줄바꿈, 셸 글자, 괄호, 글롭 글자)가 든 낱말은 뜻이 확인되지 않아 적지 않는다.
    """
    if word and all(c.isalnum() or c in RULE_SAFE_PUNCT for c in word):
        return word
    if word and all(c.isalnum() or c in RULE_SAFE_PUNCT or c == " " for c in word):
        return "'%s'" % word
    return None


def rule_word_faults(word):
    """낱말을 Bash(...) 규칙에 적을 수 없는 이유들. 적을 수 있으면 빈 목록."""
    if rule_word(word) is not None:
        return []
    if not word:
        return ["빈 낱말"]
    faults, rest = [], word
    slots = [slot for slot in SLOTS if slot in word]
    for slot in slots:
        rest = rest.replace(slot, "")
    if slots:
        faults.append("값의 자리 글자가 든 명령 (%s, 부를 때 정해지는 값)" % ", ".join(slots))
    if ")" in rest:
        faults.append("닫는 괄호가 든 낱말")
    if any(c in rest for c in RULE_GLOB_CHARS):
        faults.append("글롭 글자가 든 낱말 (명령에서의 표기 미확인)")
    other = [c for c in dict.fromkeys(rest)
             if not (c.isalnum() or c in RULE_SAFE_PUNCT or c in " )" + RULE_GLOB_CHARS)]
    if other:
        faults.append("규칙으로 적을 수 없는 글자가 든 낱말 (%s)" % json.dumps("".join(other), ensure_ascii=False))
    return faults


def rule_path_faults(path):
    """쓰기 경로를 Edit(...) 규칙에 적을 수 없는 이유들. 적을 수 있으면 빈 목록.

    규칙의 경로는 gitignore 꼴로 읽히므로, 그 꼴에서 뜻이 그대로라고 확인된 글자만 적는다:
    글자와 숫자, 안전한 구두점, 글롭 글자(*, ?, [, ]. 여기서는 이유를 내지 않고 edit_rule이 가린다),
    마디 가운데의 빈칸(" ").
    그 밖의 글자(괄호, 역슬래시, 줄바꿈, 탭, 셸 글자, !, 따옴표 등)가 든 경로와,
    마디가 빈칸으로 시작하거나 끝나는 경로(끝 빈칸은 버려져 목록에 없는 다른 경로를 가리킨다)는 적지 않는다.
    """
    if not path:
        return ["빈 경로"]
    faults, parts = [], path.split("/")
    if ")" in path:
        faults.append("닫는 괄호가 든 경로")
    if "(" in path:
        faults.append("여는 괄호가 든 경로")
    if "\\" in path:
        faults.append("역슬래시가 든 경로")
    bang = any(part.startswith("!") for part in parts)
    if bang:
        faults.append("!로 시작하는 마디가 든 경로")
    if any(part != part.strip(" ") for part in parts):
        faults.append("빈칸으로 시작하거나 끝나는 마디가 든 경로 (규칙에서 그 빈칸이 지켜지는지 미확인)")
    named = "()\\" + ("!" if bang else "")  # 위에서 이유를 따로 적은 글자
    other = "".join(c for c in dict.fromkeys(path)
                    if not (c.isalnum() or c in RULE_SAFE_PUNCT or c in RULE_PATH_GLOB_CHARS or c == " " or c in named))
    if other:  # 줄바꿈처럼 찍히지 않는 글자는 \n, \uXXXX 꼴로 적어 이유가 한 줄로 남게 한다
        faults.append("규칙으로 적을 수 없는 글자가 든 경로 (%s)" % json.dumps(other, ensure_ascii=not other.isprintable()))
    return faults


def edit_rule(path, own_work_write=False):
    """쓰기 경로 하나의 (Edit 규칙 글자 또는 None, 규칙으로 적지 못하는 이유들).

    슬래시가 든 경로는 Edit(./<경로>)다 (가운데 빈칸도 글자 그대로).
    슬래시가 없는 경로(저장소 맨 위의 파일)는 Edit(/<이름>)다. Edit(./<이름>)은 gitignore 꼴이라
    아래 폴더의 같은 이름 파일(sub/<이름>)에도 맞고, 맨 앞의 /는 주 작업 폴더의 맨 위에 붙든다.
    근거: execution-handoff-fix 진행표 "01 시작하기 전에: 격리 시험" (Claude Code 2.1.346에서
    Edit(/README.md)는 README.md 허용, sub/README.md 거부. Edit(/a b.py)도 맨 위만 허용).
    글롭 글자(*, ?, [, ])가 든 경로는 슬래시가 있든 없든 규칙으로 내지 않는다 (이유와 함께 unrendered).
    글롭이 든 규칙은 폴더 이름에 맞으면 그 아래 쓰기도 허용됐다. 근거: execution-handoff-fix/review-01.md
    "전달받은 실측" 4 (Claude Code 2.1.346에서 Edit(/s*) 하나로 sub/a.py 쓰기가 허용됨).
    예외는 하네스가 스스로 낸 작업 폴더 쓰기뿐이다 (own_work_write. tasks/*.md, eval-*.md, review-*.md는
    지금 글자 그대로 Edit(./<경로>)). 그 갈래는 경로의 글자가 아니라 항목을 만든 곳(need_write)이 정하므로,
    할 일 목록의 값(allowed_files)으로는 어떤 경로를 적어도 들어갈 수 없다. 슬래시가 없는 경로에는 걸지 않는다.
    rule_path_faults의 판정은 모든 꼴에 그대로 먼저 건다.
    """
    faults = rule_path_faults(path)
    slash = "/" in path
    if any(c in path for c in RULE_PATH_GLOB_CHARS) and not (own_work_write and slash):
        faults.append(GLOB_WRITE_REASON)
    return (None if faults else ("Edit(./%s)" if slash else "Edit(/%s)") % path), faults


def claude_rules(entry):
    """항목 하나의 (허용 규칙들, 규칙으로 적지 못하는 이유들). 이유가 하나라도 있으면 그 항목은 규칙을 내지 않는다.

    쓰기는 Edit 규칙 하나다. 슬래시가 든 경로는 Edit(./<경로>), 맨 위의 이름은 Edit(/<이름>) (edit_rule이 정하고 가린다).
    글롭이 든 쓰기 경로는 규칙을 내지 않는다. 하네스가 스스로 낸 작업 폴더 쓰기(안쪽 칸 OWN_WORK_WRITE)만 그대로 낸다.
    실행은 부분 명령마다 Bash(<낱말을 빈칸 하나로 이은 글자>) 하나이고, 출력을 받는 파일이 있으면 그 파일의
    Edit 규칙 하나를 더한다 (같은 edit_rule. 변경 기록은 작업 폴더 안이라 늘 Edit(./<경로>)다).
    파이프와 리디렉션은 안쪽 칸(SHAPE)에 든 구조로만 알아본다. 값으로 들어온 "|", ">"는 적을 수 없는 낱말일 뿐이다.
    보조 AI 부르기는 규칙이 필요 없다 (도구 목록의 Agent로만 드러난다).
    """
    if entry["kind"] == "write":
        rule, faults = edit_rule(entry["target"], entry.get(OWN_WORK_WRITE) is True)
        return ([] if faults else [rule]), faults
    if entry["kind"] != "run":
        return [], []
    parts, into = entry.get(SHAPE) or ([entry["target"]], None)
    no_message = entry.get("missing") == "commit-message"
    faults = ["커밋 메시지를 받지 못함"] if no_message else []
    for part in parts:
        if not part:
            faults.append("빈 명령")
        for word in part:
            if not (no_message and word == COMMIT_MESSAGE_SLOT):  # 그 자리의 이유는 위에 적었다
                faults += rule_word_faults(word)
    into_rule = None
    if into is not None:
        if rule_word(into) != into:
            faults.append("리디렉션의 대상이 안전한 글자만 든 낱말이 아님")
        else:
            into_rule, into_faults = edit_rule(into)
            faults += into_faults
    if faults:
        return [], list(dict.fromkeys(faults))
    rules = ["Bash(%s)" % " ".join(rule_word(word) for word in part) for part in parts]
    if into_rule is not None:
        rules.append(into_rule)
    return rules, []


def claude_format(entries):
    """목록을 Claude Code의 실행 옵션에 넣을 글자로: (쓸 도구 이름, 허용 규칙, 규칙으로 적지 못한 항목).

    규칙은 세션에 한 벌이라 누가(who)를 가리지 않고, 같은 규칙은 한 번만 낸다.
    """
    kinds = {e["kind"] for e in entries}
    tools = ["Read", "Glob", "Grep"]
    if "write" in kinds:
        tools += ["Edit", "Write"]
    if "run" in kinds:
        tools.append("Bash")
    if "agent" in kinds:
        tools.append("Agent")
    allowed, unrendered = [], []
    for entry in entries:
        rules, faults = claude_rules(entry)
        if faults:
            unrendered.append({"who": entry["who"], "kind": entry["kind"], "target": entry["target"],
                               "why": entry["why"], "reason": ", ".join(faults)})
            continue
        for rule in rules:
            if rule not in allowed:
                allowed.append(rule)
    return tools, allowed, unrendered


def cmd_needs(ctx, args):
    """필요 권한 목록. 검사를 돌리지 않고, 아무것도 만들거나 고치지 않는다. 검사 기록(state.json)에 기대지 않는다."""
    if not is_one_folder_name(args.work):  # 이 목록이 허용 규칙의 바탕이라, 대상이 작업 폴더 하나를 벗어나면 내지 않는다
        raise Stop("stop", "작업 이름이 폴더 이름 하나가 아님: " + args.work)
    if args.task is not None and args.stage != "dev":
        raise Stop("stop", "--task는 개발 단계(--stage dev)에서만 줄 수 있음")
    if args.granted is not None and args.format != "claude":  # 규칙을 하나도 주지 않은 --granted도 준 것이다
        raise Stop("stop", "--granted는 --format claude와 함께만 줄 수 있음")
    if args.branch is not None:  # 빈 이름도 준 것이다
        if args.stage != "plan":
            raise Stop("stop", "--branch는 계획 단계(--stage plan)에서만 줄 수 있음")
        if not args.branch:
            raise Stop("stop", "--branch의 이름이 비어 있음")
        if args.branch.startswith("-"):  # git switch -c가 옵션으로 읽는다
            raise Stop("stop", "--branch의 이름이 -로 시작함: " + args.branch)
    entries = NEEDS[args.stage](ctx, args)
    kinds = [e["kind"] for e in entries]
    summary = "%s의 필요 권한 %d건: 쓰기 %d, 실행 %d" % (
        STAGES[args.stage] if args.task is None else "개발 단계 할 일 " + args.task,
        len(entries), kinds.count("write"), kinds.count("run"))
    if "agent" in kinds:
        summary += ", 보조 AI 부르기 %d" % kinds.count("agent")
    out = {"verdict": "ok", "stage": args.stage,
           "entries": [{k: v for k, v in e.items() if k not in INNER_KEYS} for e in entries], "summary": summary}
    if args.format != "claude":
        return out
    tools, allowed, unrendered = claude_format(entries)
    counts = "허용 규칙 %d개, 규칙으로 적지 못한 항목 %d건" % (len(allowed), len(unrendered))
    out["summary"] += " / " + counts
    out.update(tools=tools, allowed=allowed, unrendered=unrendered)
    if args.granted is None:
        return out
    # 받은 규칙과 글자 그대로 견준다 (넓은 규칙이 좁은 규칙을 덮는지 따지지 않는다). 겹친 것은 하나로 본다
    granted = list(dict.fromkeys(rule for group in args.granted for rule in group))
    missing = [rule for rule in allowed if rule not in granted]
    extra = [rule for rule in granted if rule not in allowed]
    if missing or extra:
        raise Stop("stop", "받은 규칙이 허용 규칙과 꼭 맞지 않음: 빠진 규칙 %d개, 넘친 규칙 %d개 (%s)" % (
            len(missing), len(extra), counts), missing=missing, extra=extra)
    out["summary"] += ", 받은 규칙과 대조함: 빠진 규칙 0개, 넘친 규칙 0개"
    out.update(missing=[], extra=[])
    return out


def main(argv=None):
    p = argparse.ArgumentParser(prog="hb", description="검사를 직접 돌려 판정하고 기록한다.")
    p.add_argument("--repo", default=None, help="제품 저장소 (기본: 지금 폴더의 저장소)")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("baseline", "check", "done", "review"):
        s = sub.add_parser(name)
        s.add_argument("--work", required=True, help="작업 이름")
        if name == "baseline":
            s.add_argument("--tool", default="claude-code", help="어느 도구로 하는지 (기록용)")
        elif name == "review":
            s.add_argument("--since", default=None,
                           help="마지막 평가의 대상 커밋 (주지 않으면 평가 기록 eval-*.md를 마지막으로 바꾼 커밋의 첫 부모)")
        else:
            s.add_argument("--task", required=True, help="할 일 번호")
        if name == "check":
            s.add_argument("--phase", required=True, choices=("red", "green"))
    s = sub.add_parser("changes")
    s.add_argument("--work", required=True, help="작업 이름")
    s = sub.add_parser("preflight")
    s.add_argument("--work", required=True, help="작업 이름")
    s.add_argument("--task", default=None, help="할 일 번호 (주면 그 할 일의 통과 기록과 범위를 본다)")
    s.add_argument("--aux", action="append", default=[], help="보조검증이 쓸 경로 (여러 번 줄 수 있음)")
    s.add_argument("--deadline", default=None, help="결과를 회수해야 하는 시각 (UTC ISO 8601)")
    s.add_argument("--margin", type=int, default=120, help="검사 제한 시간에 더할 여유 초 (기본 120)")
    s = sub.add_parser("setup-fix")
    s.add_argument("--work", required=True, help="작업 이름")
    s.add_argument("--baseline", action="store_true", help="바탕 검사의 준비 데이터 정정 (--task, --phase 없이)")
    s.add_argument("--task", default=None, help="할 일 번호 (--baseline이 아니면 필수)")
    s.add_argument("--phase", default=None, choices=("before", "after"), help="--baseline이 아니면 필수")
    s.add_argument("select", nargs="*", help="-- 뒤에 테스트를 고르는 인자 (before만)")
    s = sub.add_parser("needs")
    s.add_argument("--work", required=True, help="작업 이름")
    s.add_argument("--stage", required=True, choices=tuple(STAGES), help="어느 단계의 목록인지")
    s.add_argument("--task", default=None, help="할 일 번호 (개발 단계에서만. 주면 그 할 일 하나의 목록을 낸다)")
    s.add_argument("--commit-message", default=None,
                   help="커밋 메시지 (계획·평가·검수 단계의 커밋과, --task를 준 할 일의 커밋에 쓰인다. "
                        "주지 않으면 자리 글자가 남는다)")
    s.add_argument("--branch", default=None,
                   help="만들 작업 브랜치의 이름 (계획 단계에서만. 주지 않으면 자리 글자가 남는다)")
    s.add_argument("--format", default=None, choices=("claude",),
                   help="claude면 Claude Code 실행 옵션에 넣을 글자(tools, allowed, unrendered)를 더 낸다")
    s.add_argument("--granted", action="append", nargs="*", default=None,
                   help="실제로 줄 허용 규칙들 (--format claude와 함께. allowed와 글자 그대로 견준다. 여러 번 주면 합친다)")
    args = p.parse_args(argv)
    try:
        need_work = not (args.cmd == "needs" and args.stage == "plan")  # 계획은 작업 폴더를 만드는 단계다
        out = {"baseline": cmd_baseline, "check": cmd_check, "done": cmd_done,
               "review": cmd_review, "preflight": cmd_preflight, "changes": cmd_changes,
               "setup-fix": cmd_setup_fix, "needs": cmd_needs}[args.cmd](Ctx(args, need_work), args)
    except Stop as e:
        out = e.out
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["verdict"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
