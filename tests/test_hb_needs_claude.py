"""hb needs 명령의 테스트: Claude Code 실행 옵션 표기(--format claude)와 받은 권한 대조(--granted).

상황마다 임시 git 저장소에 할 일 둘짜리 작업 폴더를 만들고, 실제 hb.py를 subprocess로 부른다.
needs는 검사를 돌리지 않으므로 pytest가 깔리지 않은 파이썬에서도 돈다.
맨 아래 묶음(NeedsTaskStopRegressionCase)은 앞 할 일에서 테스트 없이 구현만 된 멈춤 갈래의 회귀 방지다(--format 없이 부른다).

이 테스트가 기대는 글자(진행표 "03 시작하기 전에: 표기 확인"과 지휘가 정한 것):
  더해지는 칸   --format claude를 주면 tools, allowed, unrendered. --granted를 주면 missing, extra도
  tools         늘 Read, Glob, Grep. 쓰기 항목이 있으면 Edit, Write. 실행 항목이 있으면 Bash. 보조 AI 항목이 있으면 Agent
  쓰기 항목     규칙 하나. 슬래시가 든 대상은 Edit(./<대상>), 슬래시가 없는 대상(저장소 맨 위의 파일)은 Edit(/<대상>)
                (execution-handoff-fix 진행표 "01 시작하기 전에: 격리 시험". Edit(./<이름>)은 아래 폴더의 같은 이름 파일에도 맞는다).
                할 일의 allowed_files에 글롭 글자(*, ?, [, ])가 든 경로는 슬래시가 있든 없든 규칙이 아니라
                unrendered다 (이유에 "글롭이 든 쓰기 경로". 글롭이 폴더 이름에 맞으면 그 아래까지 열린다).
                지휘가 쓰는 작업 폴더 안의 글롭(tasks/*.md, eval-*.md, review-*.md)은 글자 그대로 규칙이다.
                Write(...) 꼴은 내지 않는다.
                경로에 괄호, 역슬래시, !로 시작하는 마디가 있으면 unrendered
  실행 항목     낱말을 빈칸 하나로 이어 Bash(<글자>). 안전한 글자(글자, 숫자, _ - . / : = @ % + ,)만 든 낱말은 그대로,
                안전한 글자와 빈칸만 든 낱말은 작은따옴표로 싼다. 그 밖의 글자가 든 낱말이 있으면 그 항목은 unrendered
                (빈칸은 " " 하나만 뜻한다. 탭이 든 낱말은 작은따옴표로 싸지 않고 unrendered다)
  파이프        목록이 낱말 "|"로 낸 자리(검토 앞뒤 세 명령)에서 쪼개 부분 명령마다 규칙 하나
  리디렉션      목록이 낱말 ">"로 낸 자리(변경 기록 뜨기)에서 앞은 Bash(...) 하나, 대상은 Edit(./<대상>) 하나
                (대상은 늘 작업 폴더 안이라 슬래시가 든다)
  값의 |, >     할 일 목록(할 일 번호 포함), 검사 계약(aux, command), 커밋 메시지, 작업 이름으로 들어온 "|", ">"는
                쪼개지 않는다 (그 낱말이 든 항목은 unrendered)
  unrendered    원래 항목의 칸(who, kind, target, why)에 reason. 한 부분이라도 규칙이 못 되면 항목이 통째로 간다
  보조 AI 항목  allowed에도 unrendered에도 없다 (tools의 Agent로만 드러난다)
  대조          allowed와 글자 그대로, 겹친 것은 하나로 보고 견준다. 꼭 맞을 때만 ok.
                멈출 때는 missing과 extra 두 칸이 모두 있고 entries 칸이 없다
                --granted에 규칙을 하나도 주지 않아도 대조한다 (빈 집합으로 견준다. allowed가 비어 있을 때만 ok)
                --granted를 여러 번 주면 그 규칙을 모두 합쳐 견준다 (마지막 것만 남기지 않는다)
                --format claude 없이 --granted를 주면 멈춘다 (규칙을 하나도 주지 않은 --granted도 준 것이다)
하네스 명령과 테스트 명령의 앞머리(파이썬, hb.py, 저장소의 경로)는 돌리는 환경의 것이라, 기대 글자에 그 값을 끼워 넣는다.
그 경로에 안전한 글자와 빈칸 밖의 글자가 있으면 이 테스트는 그 명령의 규칙을 기대할 수 없어 실패한다.
실행: <python> -m pytest tests/test_hb_needs_claude.py
"""
import collections
import json
import os
import re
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
# 두 할 일은 파일도 테스트 인자도 겹치지 않는다 (앞 할 일의 테스트와 같은 가짜 저장소다)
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
MESSAGE = "feat: 알파 기능"
MESSAGE_SLOT = "<커밋 메시지>"
JEST_COMMAND = "run-product-tests-4417"

ENTRY_KEYS = ("who", "kind", "target", "why")
PLAIN_KEYS = {"verdict", "stage", "entries", "summary"}  # --format을 주지 않았을 때의 출력 칸
CLAUDE_KEYS = ("tools", "allowed", "unrendered")
READ_TOOLS = {"Read", "Glob", "Grep"}
SAFE_PUNCT = "_-./:=@%+,"
RULE_SHAPE = re.compile(r"\A(Edit|Bash)\((.*)\)\Z", re.S)
# Bash(...) 속에 있으면 안 되는 글자: 괄호, 셸 글자, 큰따옴표, 줄바꿈, 글롭 글자
BASH_BAD_CHARS = "()|<>;&$`\\\"!#~\n*?["
# rules_with가 돌리는 환경의 경로 자리에 바꿔 넣는 글자. 규칙에서 뜻이 있는 글자가 아니고, 테스트가 찾는 어떤 글에도 없다
# (꺾쇠가 든 글자를 넣으면 ">"나 자리 글자를 찾는 확인이 환경 경로가 든 규칙마다 걸린다)
ENV_MARK = "¤"

# --- 고정된 글자로 적은 기대 규칙 ---
INDEX_RULE = "Edit(./.harness/artifacts/work/w1/INDEX.md)"
ADD_WORK_RULE = "Bash(git add .harness/artifacts/work/w1)"
GIT_READ_RULES = ["Bash(git status)", "Bash(git log -1 --oneline)", "Bash(git diff --cached --name-only)"]
# 검토 앞뒤 세 명령은 파이프에서 쪼개 다섯 규칙이 된다 (Bash(shasum)은 두 명령에서 나오지만 한 번이다)
REVIEW_GUARD_RULES = [
    "Bash(git diff HEAD)",
    "Bash(shasum)",
    "Bash(git status --porcelain)",
    "Bash(git ls-files -o --exclude-standard -z)",
    "Bash(xargs -0 shasum)",
]
# 통째로 적은 규칙은 맞는지 확인되지 않아 내지 않는다
WHOLE_PIPE_RULES = [
    "Bash(git diff HEAD | shasum)",
    "Bash(git ls-files -o --exclude-standard -z | xargs -0 shasum | shasum)",
    "Bash(git ls-files -o --exclude-standard -z | xargs -0 shasum)",
    "Bash(xargs -0 shasum | shasum)",
]
# alpha_mod_7731.py는 저장소 맨 위의 파일이라 Edit(/<이름>)이다 (Edit(./alpha_mod_7731.py)는 sub/alpha_mod_7731.py에도 맞는다)
A_EDITS = ["Edit(/alpha_mod_7731.py)", "Edit(./tests/test_alpha_7731.py)"]
A_LOG = "Edit(./.harness/artifacts/work/w1/logs/01-impl-diff.log)"
A_DIFF = "Bash(git diff HEAD -- alpha_mod_7731.py tests/test_alpha_7731.py)"
A_WHOLE_DIFF = ("Bash(git diff HEAD -- alpha_mod_7731.py tests/test_alpha_7731.py"
                " > .harness/artifacts/work/w1/logs/01-impl-diff.log)")
A_ADD = "Bash(git add alpha_mod_7731.py tests/test_alpha_7731.py)"
A_COMMIT = ("Bash(git commit -m 'feat: 알파 기능' -- alpha_mod_7731.py tests/test_alpha_7731.py"
            " .harness/artifacts/work/w1)")
A_COMMIT_SLOT = ("Bash(git commit -m <커밋 메시지> -- alpha_mod_7731.py tests/test_alpha_7731.py"
                 " .harness/artifacts/work/w1)")
B_EDITS = ["Edit(./lib/beta_mod_9942.py)", "Edit(./tests/test_beta_9942.py)", "Edit(./data/beta_9942.json)"]
B_LOG = "Edit(./.harness/artifacts/work/w1/logs/02-impl-diff.log)"
B_DIFF = "Bash(git diff HEAD -- lib/beta_mod_9942.py tests/test_beta_9942.py data/beta_9942.json)"
B_ADD = "Bash(git add lib/beta_mod_9942.py tests/test_beta_9942.py data/beta_9942.json)"
WORK_EDITS = {
    "spec": "Edit(./.harness/artifacts/work/w1/spec.md)",
    "tasks.json": "Edit(./.harness/artifacts/work/w1/tasks.json)",
    "tasks": "Edit(./.harness/artifacts/work/w1/tasks/*.md)",
    "eval": "Edit(./.harness/artifacts/work/w1/eval-*.md)",
    "review": "Edit(./.harness/artifacts/work/w1/review-*.md)",
}
# allowed에 없는 규칙들. 띄우는 쪽이 지금 주곤 하는 것과 넓은 규칙
NEVER_ALLOWED = ["Read", "Glob", "Grep", "Agent(hb:implementer)", "Skill(hb:dev)"]

# 커밋 메시지나 테스트 인자에 들면 그 명령을 규칙으로 적을 수 없는 글 (닫는 괄호는 따로 본다)
UNSAFE_TEXTS = {
    "작은따옴표": "it's done",
    "큰따옴표": 'say "hi"',
    "달러": "cost $HOME",
    "명령 치환": "$(id)",
    "백틱": "run `id`",
    "세미콜론": "a; b",
    "앰퍼샌드": "a && b",
    "파이프": "a | b",
    "값이 통째로 파이프": "|",  # 목록이 구조로 내는 낱말과 글자가 같다. 값이므로 그 자리에서 쪼개지 않는다
    "오른쪽 꺾쇠": "a > b",
    "값이 통째로 오른쪽 꺾쇠": ">",
    "왼쪽 꺾쇠": "a < b",
    "역슬래시": "a\\b",
    "느낌표": "wow!",
    "샵": "#1 fix",
    "물결": "~x",
    "줄바꿈": "line1\nline2",
    "탭": "a\tb",  # 빈칸이 아니다. 작은따옴표로 싸지 않는다
    "별": "feat: *",
    "물음표": "what?",
    "대괄호": "[x] y",
    "여는 괄호": "open( paren",
    "중괄호": "a{b}",
}
CLOSING_PAREN_TEXTS = ("fix(a): b", "a ) b", "끝)")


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
    """쓰기 경로 하나의 규칙 글자. 슬래시가 든 경로는 Edit(./<경로>), 슬래시가 없는 경로(맨 위의 파일)는 Edit(/<이름>)."""
    return ("Edit(./%s)" if "/" in path else "Edit(/%s)") % path


def rules_of(entry):
    """unrendered에 없는 항목 하나가 내야 하는 규칙들. 적을 수 없는 부분이 있으면 None.

    unrendered에 없는 항목에만 쓴다. 그런 항목의 "|"와 ">"는 목록이 구조로 낸 낱말이다
    (값으로 들어온 "|", ">"가 든 항목은 unrendered에 있어야 하고, 그것은 테스트마다 따로 본다).
    """
    if entry["kind"] == "write":
        return [edit_rule(entry["target"])]
    if entry["kind"] != "run":
        return []
    words, rules = list(entry["target"]), []
    if ">" in words:
        at = words.index(">")
        tail = words[at + 1:]
        if len(tail) != 1 or rule_word(tail[0]) != tail[0]:  # 대상은 안전한 글자만 든 낱말 하나여야 한다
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


def numbers(text):
    """글에 든 수들 (이어진 숫자는 수 하나다. 23에는 3이 들어 있지 않다)."""
    return [int(n) for n in re.findall(r"\d+", text)]


def changed_task(task, **changes):
    return dict(task, **changes)


def four(entry):
    return [entry[k] for k in ENTRY_KEYS]


class NeedsClaudeBase(unittest.TestCase):
    """가짜 저장소와 도우미. 테스트는 아래 묶음들에 있다."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="hb-needs-claude-")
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

    # --- 가짜 저장소 ---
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

    def use_jest_contract(self, command=(JEST_COMMAND, "--ci")):
        self.set_contract(base={
            "version": 1, "runner": "jest", "command": list(command), "full_args": [],
            "timeout_seconds": 60, "test_globs": ["*.test.txt"]})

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
                self.git("status", "--porcelain"),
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
        self.assertTrue(out["entries"], out)
        return out

    def claude(self, stage, *args, work=WORK):
        """--format claude로 ok로 낸 출력 전체. 세 칸의 모양과, 세 칸이 중립 목록과 맞는지까지 확인해서 돌려준다."""
        rc, out = self.needs(stage, *args, "--format", "claude", work=work)
        self.assertEqual((rc, out.get("verdict")), (0, "ok"), out)
        self.assertClaudeShape(out)
        return out

    def task_claude(self, task_id, *args):
        return self.claude("dev", "--task", task_id, *args)

    def granted(self, stage, rules, *args, work=WORK):
        """받은 규칙들과 대조한 결과 (종료 코드, 출력). --granted는 맨 뒤에 준다."""
        return self.needs(stage, *args, "--format", "claude", "--granted", *rules, work=work)

    # --- 확인 ---
    def assertSame(self, got, want, note=None):
        """두 목록이 순서만 빼고 꼭 같다(같은 것이 두 번 나오면 두 번으로 센다). 빠진 것과 넘친 것을 따로 보여 준다."""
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
        self.assertNotIn("entries", out, (note, out))  # 멈출 때는 쓸 수 있는 목록을 내지 않는다 (빈 목록도 내지 않는다)

    def assertRuleText(self, rule):
        """규칙 하나의 글자: Edit(./슬래시가 든 경로)나 Edit(/슬래시가 없는 이름)이거나 Bash(명령)이고,
        확인되지 않은 표기가 들어 있지 않다."""
        self.assertIsInstance(rule, str, rule)
        found = RULE_SHAPE.match(rule)
        self.assertTrue(found, "Edit(...)도 Bash(...)도 아닌 규칙: %r" % (rule,))
        name, inner = found.group(1), found.group(2)
        self.assertTrue(inner.strip(), rule)
        if name == "Edit":
            if inner.startswith("./"):  # 슬래시가 없는 이름을 이 꼴로 내면 아래 폴더의 같은 이름 파일에도 맞는다
                self.assertIn("/", inner[2:], "맨 위의 이름이 Edit(./<이름>)으로 나옴: %r" % (rule,))
            else:
                self.assertTrue(inner.startswith("/") and not inner.startswith("//"), rule)
                self.assertNotIn("/", inner[1:], "슬래시가 든 경로가 Edit(/<경로>)로 나옴: %r" % (rule,))
                self.assertTrue(inner[1:], rule)
            self.assertEqual([c for c in "()\\" if c in inner], [], rule)
            self.assertEqual([part for part in inner.split("/") if part.startswith("!")], [], rule)
        else:
            self.assertEqual([c for c in BASH_BAD_CHARS if c in inner], [], rule)
            self.assertEqual(inner.count("'") % 2, 0, rule)

    def assertClaudeShape(self, out):
        """세 칸의 모양. 그리고 allowed가 unrendered에 없는 쓰기·실행 항목들의 규칙과 꼭 맞는다 (그 밖의 규칙이 없다)."""
        entries = out.get("entries")
        self.assertIsInstance(entries, list, out)
        for key in CLAUDE_KEYS:
            self.assertIsInstance(out.get(key), list, (key, out))
        tools, allowed, unrendered = out["tools"], out["allowed"], out["unrendered"]
        # tools: 항목의 종류가 정한다. 겹침이 없다
        for name in tools:
            self.assertIsInstance(name, str, tools)
        self.assertEqual(len(tools), len(set(tools)), tools)
        kinds = {e["kind"] for e in entries}
        want_tools = set(READ_TOOLS)
        if "write" in kinds:
            want_tools |= {"Edit", "Write"}
        if "run" in kinds:
            want_tools |= {"Bash"}
        if "agent" in kinds:
            want_tools |= {"Agent"}
        self.assertEqual(set(tools), want_tools, tools)
        # allowed: 규칙 글자, 겹침이 없다
        for rule in allowed:
            self.assertRuleText(rule)
        self.assertEqual(len(allowed), len(set(allowed)), sorted(allowed))
        # unrendered: 목록에 있는 쓰기·실행 항목 그대로에 이유가 붙는다
        entry_count = collections.Counter(json.dumps(four(e), ensure_ascii=False) for e in entries)
        left_count = collections.Counter()
        for item in unrendered:
            self.assertIsInstance(item, dict, unrendered)
            for key in ENTRY_KEYS:
                self.assertIn(key, item, item)
            self.assertIn(item["kind"], ("write", "run"), item)  # 보조 AI 항목은 여기에 없다
            self.assertIsInstance(item.get("reason"), str, item)
            self.assertTrue(item["reason"].strip(), item)
            left_count[json.dumps(four(item), ensure_ascii=False)] += 1
        self.assertEqual(sorted((left_count - entry_count).elements()), [], "목록에 없는 항목이 unrendered에 있음")
        # allowed는 나머지 쓰기·실행 항목의 규칙 그대로다
        want = []
        for entry in entries:
            if entry["kind"] not in ("write", "run") or json.dumps(four(entry), ensure_ascii=False) in left_count:
                continue
            rules = rules_of(entry)
            self.assertIsNotNone(rules, "규칙으로 적을 수 없는 낱말이 든 항목이 unrendered에 없음: %r" % (entry,))
            want += rules
        self.assertSame(allowed, sorted(set(want)), "allowed가 unrendered에 없는 항목들의 규칙과 다름")

    def unrendered_targets(self, out, kind=None):
        return [u["target"] for u in out["unrendered"] if kind is None or u["kind"] == kind]

    def assertUnrendered(self, out, target, reason_has=None):
        """대상이 target인 항목이 unrendered에 하나 있다. 그 항목을 돌려준다."""
        found = [u for u in out["unrendered"] if u["target"] == target]
        self.assertEqual(len(found), 1, (target, out["unrendered"]))
        if reason_has is not None:
            self.assertIn(reason_has, found[0]["reason"], found[0])
        return found[0]

    def rules_with(self, out, text, prefix=""):
        """allowed에서 prefix로 시작하고 text가 든 규칙들. 돌리는 환경의 경로(저장소, hb.py, 파이썬)에 든 글자는 세지 않는다.

        환경의 경로는 ENV_MARK 한 글자로 바꿔 놓고 찾는다. 찾는 글에 그 글자가 있으면 결과를 믿을 수 없어 실패로 둔다.
        """
        self.assertTrue(text, "찾는 글이 비어 있음 (모든 규칙에 맞는다)")
        self.assertNotIn(ENV_MARK, text, "찾는 글에 환경 경로 자리의 글자가 들어 있음")
        env_paths = sorted((self.repo, HB_ABS, sys.executable), key=len, reverse=True)  # 긴 것부터 (하나가 다른 것의 앞머리여도 통째로 바뀐다)
        found = []
        for rule in out["allowed"]:
            shown = rule
            for word in env_paths:
                shown = shown.replace(word, ENV_MARK)
            if rule.startswith(prefix) and text in shown:
                found.append(rule)
        return found

    def assertNoRuleWith(self, out, text):
        self.assertEqual(self.rules_with(out, text), [], text)

    # --- 기대 글자 ---
    def env_words(self):
        """돌리는 환경의 낱말 셋(파이썬, hb.py, 저장소)을 규칙에 적는 글자."""
        texts = [rule_word(w) for w in (sys.executable, HB_ABS, self.repo)]
        self.assertNotIn(None, texts, "테스트를 돌리는 환경의 경로에 규칙으로 적을 수 없는 글자가 있음")
        return texts

    def hb_rule(self, tail):
        """하네스 명령의 규칙. tail은 하위 명령부터의 글자다."""
        python, program, repo = self.env_words()
        return "Bash(%s %s --repo %s %s)" % (python, program, repo, tail)

    def pytest_rule(self, tail):
        return "Bash(%s -m pytest %s)" % (self.env_words()[0], tail)

    def hb_words(self, name, *rest, work=WORK):
        return [sys.executable, HB_ABS, "--repo", self.repo, name, "--work", work, *rest]

    def task_hb_rules(self, task_text):
        """할 일 하나의 하네스 명령 여섯. task_text는 --task 뒤에 오는 글자다."""
        return [
            self.hb_rule("preflight --work w1 --task " + task_text),
            self.hb_rule("check --work w1 --task %s --phase red" % task_text),
            self.hb_rule("check --work w1 --task %s --phase green" % task_text),
            self.hb_rule("done --work w1 --task " + task_text),
            self.hb_rule("setup-fix --work w1 --task %s --phase before" % task_text),
            self.hb_rule("setup-fix --work w1 --task %s --phase after" % task_text),
        ]

    def want_task_a(self, commit=A_COMMIT):
        """할 일 01의 규칙 전체 (커밋 메시지 MESSAGE). commit이 None이면 커밋 규칙이 없는 것."""
        rules = (A_EDITS + [INDEX_RULE, A_LOG, self.pytest_rule("tests/test_alpha_7731.py")]
                 + self.task_hb_rules("01") + GIT_READ_RULES + REVIEW_GUARD_RULES + [A_DIFF, A_ADD, ADD_WORK_RULE])
        return rules + ([commit] if commit else [])

    def want_task_a_first_file_only(self):
        """할 일 01에서 둘째 파일이 규칙이 못 될 때: 그 파일의 쓰기와, 파일 낱말이 든 올리기·변경 기록·커밋이 빠진다."""
        gone = {A_EDITS[1], A_ADD, A_DIFF, A_LOG, A_COMMIT}
        return [r for r in self.want_task_a() if r not in gone]

    def want_task_b_without_commit(self):
        """할 일 02의 규칙 전체 (커밋 메시지를 받지 못해 커밋 규칙이 없다)."""
        return (B_EDITS + [INDEX_RULE, B_LOG, self.pytest_rule("tests/test_beta_9942.py -k trim_9942")]
                + self.task_hb_rules("02") + GIT_READ_RULES + REVIEW_GUARD_RULES + [B_DIFF, B_ADD, ADD_WORK_RULE])

    def a_run_targets(self, files, message=MESSAGE):
        """할 일 01에서 파일 낱말이 든 실행 항목 셋의 대상: 올리기, 변경 기록 뜨기, 커밋."""
        return [
            ["git", "add", *files],
            ["git", "diff", "HEAD", "--", *files, ">", WORK_DIR + "/logs/01-impl-diff.log"],
            ["git", "commit", "-m", message, "--", *files, WORK_DIR],
        ]

    def a_commit_target(self, message):
        return ["git", "commit", "-m", message, "--", *TASK_A["allowed_files"], WORK_DIR]

    def a_number_targets(self, task_id):
        """할 일 01의 번호를 task_id로 바꿨을 때, 그 번호가 낱말로 든 실행 항목 일곱의 대상: 하네스 명령 여섯과 변경 기록 뜨기."""
        return [
            self.hb_words("preflight", "--task", task_id),
            self.hb_words("check", "--task", task_id, "--phase", "red"),
            self.hb_words("check", "--task", task_id, "--phase", "green"),
            self.hb_words("done", "--task", task_id),
            self.hb_words("setup-fix", "--task", task_id, "--phase", "before"),
            self.hb_words("setup-fix", "--task", task_id, "--phase", "after"),
            ["git", "diff", "HEAD", "--", *TASK_A["allowed_files"], ">",
             "%s/logs/%s-impl-diff.log" % (WORK_DIR, task_id)],
        ]


class NeedsClaudeFormatCase(NeedsClaudeBase):
    """C5: --format claude가 내는 tools, allowed, unrendered."""

    STAGE_CALLS = (
        ("plan", ()),
        ("dev", ()),
        ("dev", ("--task", "01", "--commit-message", MESSAGE)),
        ("dev", ("--task", "02")),
        ("eval", ()),
        ("review", ()),
    )

    # --- 세 칸이 더해지고, 주지 않으면 그대로다 ---
    def test_c5_format_claude_adds_three_fields_to_the_same_neutral_list_in_every_stage(self):
        for stage, args in self.STAGE_CALLS:
            plain = self.plain(stage, *args)
            self.assertEqual(set(plain), PLAIN_KEYS, (stage, args))  # --format을 주지 않으면 세 칸이 없다
            out = self.claude(stage, *args)
            for key in sorted(PLAIN_KEYS) + list(CLAUDE_KEYS):
                self.assertIn(key, out, (stage, args, key))
            self.assertEqual(out["stage"], stage, (stage, args))
            self.assertEqual(out["entries"], plain["entries"], (stage, args))  # 중립 목록은 주지 않았을 때와 같다
            self.assertEqual(set(self.plain(stage, *args)), PLAIN_KEYS, (stage, args))  # 부른 뒤에도 그대로다

    def test_c5_tools_are_read_tools_plus_edit_write_bash_and_agent_only_when_agents_are_called(self):
        without_agent = {"Read", "Glob", "Grep", "Edit", "Write", "Bash"}
        for stage, args in self.STAGE_CALLS:
            out = self.claude(stage, *args)
            want = without_agent | {"Agent"} if "--task" in args else without_agent
            self.assertEqual(sorted(out["tools"]), sorted(want), (stage, args))  # 겹침 없이 꼭 이것들이다

    # --- 단계마다 규칙이 꼭 맞는다 ---
    def test_c5_plan_rules_are_work_file_edits_work_add_and_preflight_and_slot_commands_are_unrendered(self):
        out = self.claude("plan")
        self.assertSame(out["allowed"], [
            WORK_EDITS["spec"], INDEX_RULE, WORK_EDITS["tasks.json"],
            "Edit(./.harness/artifacts/work/w1/tasks/*.md)",
            "Bash(git add .harness/artifacts/work/w1)",
            self.hb_rule("preflight --work w1"),
        ])
        self.assertSame(self.unrendered_targets(out), [
            ["git", "switch", "-c", "<작업 브랜치>"],
            ["git", "commit", "-m", "<커밋 메시지>"],
        ])
        self.assertNotIn("Bash(git switch -c <작업 브랜치>)", out["allowed"])
        self.assertNotIn("Bash(git commit -m <커밋 메시지>)", out["allowed"])
        self.assertNoRuleWith(out, "git switch")
        self.assertNoRuleWith(out, "git commit")

    def test_c5_dev_start_rules_are_status_preflight_baseline_and_index_edit_with_nothing_unrendered(self):
        out = self.claude("dev")
        self.assertSame(out["allowed"], [
            "Bash(git status)",
            self.hb_rule("preflight --work w1"),
            self.hb_rule("baseline --work w1"),
            "Edit(./.harness/artifacts/work/w1/INDEX.md)",
        ])
        self.assertEqual(out["unrendered"], [])

    def test_c5_eval_rules_are_record_edits_and_read_git_and_diff_with_slots_and_paren_is_unrendered(self):
        out = self.claude("eval")
        self.assertSame(out["allowed"], [
            "Edit(./.harness/artifacts/work/w1/eval-*.md)", INDEX_RULE,
            WORK_EDITS["tasks.json"], WORK_EDITS["tasks"],
            "Bash(git status --porcelain)", "Bash(git rev-parse HEAD)", ADD_WORK_RULE,
            self.hb_rule("changes --work w1"),
        ])
        # 변경 비교는 changes 명령 하나다. 커밋 번호의 자리도 닫는 괄호도 없어 규칙 하나가 된다 (unrendered에 남는 것은 커밋뿐이다)
        targets = [e["target"] for e in out["entries"]]
        self.assertIn(self.hb_words("changes"), targets)
        self.assertEqual([t for t in targets if isinstance(t, list) and t[:2] == ["git", "diff"]], [])
        self.assertSame(self.unrendered_targets(out), [["git", "commit", "-m", "<커밋 메시지>"]])
        self.assertEqual(self.rules_with(out, " changes "), [self.hb_rule("changes --work w1")])
        for item in out["unrendered"]:
            words = item["target"] if isinstance(item["target"], list) else [item["target"]]
            for text in ("<시작 커밋>", "<평가 대상 커밋>", "exclude"):
                self.assertEqual([w for w in words if text in w], [], item)
        self.assertNoRuleWith(out, "git diff")
        self.assertNoRuleWith(out, "git commit")
        self.assertNoRuleWith(out, "exclude")

    def test_c5_review_rules_are_record_edits_and_read_git_and_review_command_with_slot_is_unrendered(self):
        out = self.claude("review")
        self.assertSame(out["allowed"], [
            "Edit(./.harness/artifacts/work/w1/review-*.md)", INDEX_RULE,
            WORK_EDITS["tasks.json"], WORK_EDITS["tasks"],
            "Bash(git rev-parse HEAD)", "Bash(git status --porcelain)", ADD_WORK_RULE,
            self.hb_rule("review --work w1"),
        ])
        # 검수 명령에는 --since도 값의 자리도 없어 규칙 하나가 된다 (unrendered에 남는 것은 커밋뿐이다)
        self.assertIn(self.hb_words("review"), [e["target"] for e in out["entries"]])
        self.assertSame(self.unrendered_targets(out), [["git", "commit", "-m", "<커밋 메시지>"]])
        self.assertEqual(self.rules_with(out, " review "), [self.hb_rule("review --work w1")])
        self.assertNoRuleWith(out, "--since")
        self.assertNoRuleWith(out, "git commit")

    def test_c5_no_rule_in_any_stage_has_a_slot_text(self):
        for stage, args in self.STAGE_CALLS:
            out = self.claude(stage, *args)
            for slot in ("<작업 브랜치>", "<커밋 메시지>"):
                self.assertNoRuleWith(out, slot)
                holders = [e for e in out["entries"] if e["kind"] == "run" and slot in e["target"]]
                for entry in holders:  # 자리 글자가 든 항목은 missing 칸이 없어도 unrendered다
                    self.assertUnrendered(out, entry["target"])
            # 검수 명령의 자리(<마지막 평가의 대상 커밋>)와 변경 비교의 두 자리(<시작 커밋>, <평가 대상 커밋>)는 없어졌다.
            # 어느 단계의 목록에도 규칙에도 남지 않는다
            for gone in ("<마지막 평가의 대상 커밋>", "<시작 커밋>", "<평가 대상 커밋>"):
                self.assertNoRuleWith(out, gone)
                self.assertEqual([e["target"] for e in out["entries"] if e["kind"] == "run" and gone in e["target"]],
                                 [], (stage, args, gone))

    def test_c5_task_rules_with_commit_message_are_exactly_the_rules_of_that_task(self):
        out = self.task_claude("01", "--commit-message", MESSAGE)
        self.assertSame(out["allowed"], self.want_task_a())
        self.assertEqual(len(out["allowed"]), 23)
        self.assertEqual(out["unrendered"], [])
        self.assertNoRuleWith(out, "9942")  # 다른 할 일의 파일, 테스트 인자가 없다
        self.assertNoRuleWith(out, "02-impl-diff")
        self.assertNoRuleWith(out, "--task 02")

    def test_c5_other_task_rules_without_commit_message_are_exactly_its_own_and_commit_is_unrendered(self):
        out = self.task_claude("02")
        self.assertSame(out["allowed"], self.want_task_b_without_commit())
        commit = ["git", "commit", "-m", MESSAGE_SLOT, "--", *TASK_B["allowed_files"], WORK_DIR]
        self.assertSame(self.unrendered_targets(out), [commit])
        self.assertNoRuleWith(out, "7731")
        self.assertNoRuleWith(out, "01-impl-diff")
        self.assertNoRuleWith(out, "--task 01")

    def test_c5_harness_and_test_commands_are_rules_joined_by_one_space(self):
        out = self.task_claude("02", "--commit-message", MESSAGE)
        python, program, repo = self.env_words()
        for tail in ("preflight --work w1 --task 02", "check --work w1 --task 02 --phase red",
                     "check --work w1 --task 02 --phase green", "done --work w1 --task 02",
                     "setup-fix --work w1 --task 02 --phase before", "setup-fix --work w1 --task 02 --phase after"):
            self.assertIn("Bash(%s %s --repo %s %s)" % (python, program, repo, tail), out["allowed"])
        self.assertIn("Bash(%s -m pytest tests/test_beta_9942.py -k trim_9942)" % python, out["allowed"])
        self.assertEqual(len(self.rules_with(out, " --repo ")), 6, out["allowed"])
        self.assertEqual(len(self.rules_with(out, " -m pytest ")), 1, out["allowed"])

    def test_c5_non_pytest_runner_test_command_is_a_rule_of_contract_command_then_check_args(self):
        self.use_jest_contract()
        out = self.task_claude("02", "--commit-message", MESSAGE)
        self.assertIn("Bash(run-product-tests-4417 --ci tests/test_beta_9942.py -k trim_9942)", out["allowed"])
        self.assertNoRuleWith(out, "pytest")

    # --- 쓰기 항목 ---
    def test_c5_each_write_entry_is_one_edit_rule_and_there_is_no_write_rule(self):
        for task, edits, args in ((TASK_A, A_EDITS, ("--commit-message", MESSAGE)), (TASK_B, B_EDITS, ())):
            out = self.task_claude(task["id"], *args)
            for rule in edits:
                self.assertEqual(out["allowed"].count(rule), 1, rule)
            self.assertEqual(out["allowed"].count(INDEX_RULE), 1, task["id"])
            writes = [e["target"] for e in out["entries"] if e["kind"] == "write"]
            self.assertEqual(len(writes), len(task["allowed_files"]) + 1, writes)
            # Edit 규칙은 쓰기 항목마다 하나와, 변경 기록의 대상 하나다
            self.assertEqual(len([r for r in out["allowed"] if r.startswith("Edit(")]), len(writes) + 1, task["id"])
            self.assertEqual([r for r in out["allowed"] if r.startswith("Write")], [], task["id"])
            self.assertEqual([r for r in out["allowed"] if r in ("Edit", "Write", "Bash")], [], task["id"])

    def test_c5_glob_paths_in_allowed_files_are_unrendered_writes_and_not_edit_rules(self):
        globs = ["tests/*.py", "docs/**/*.md", "data/file?_3158.json"]
        files = ["alpha_mod_7731.py"] + globs
        self.set_tasks(changed_task(TASK_A, allowed_files=files), TASK_B)
        out = self.task_claude("01", "--commit-message", MESSAGE)
        self.assertEqual(out["allowed"].count("Edit(/alpha_mod_7731.py)"), 1)
        self.assertNotIn("Edit(./alpha_mod_7731.py)", out["allowed"])  # 맨 위의 파일은 예전 꼴로 나오지 않는다
        # 글롭이 든 쓰기는 규칙이 아니라 unrendered다 (글롭이 폴더 이름에 맞으면 그 아래까지 열린다)
        self.assertSame(self.unrendered_targets(out, "write"), globs)
        for path in globs:
            item = self.assertUnrendered(out, path, "글롭이 든 쓰기 경로")
            self.assertEqual((item["who"], item["kind"]), ("implementer", "write"), path)
            for form in ("Edit(./%s)", "Edit(/%s)", "Edit(//%s)"):
                self.assertNotIn(form % path, out["allowed"], path)
        self.assertEqual([r for r in out["allowed"] if r.startswith("Edit(") and any(c in r for c in "*?[]")], [])
        self.assertSame(out["allowed"], self.want_task_a_first_file_only())

    def test_c5_glob_in_allowed_files_has_no_edit_rule_and_add_diff_log_and_commit_are_unrendered(self):
        files = ["alpha_mod_7731.py", "src/*.py"]
        self.set_tasks(changed_task(TASK_A, allowed_files=files), TASK_B)
        out = self.task_claude("01", "--commit-message", MESSAGE)
        self.assertNotIn("Edit(./src/*.py)", out["allowed"])
        item = self.assertUnrendered(out, "src/*.py", "글롭이 든 쓰기 경로")
        self.assertEqual((item["who"], item["kind"]), ("implementer", "write"))
        self.assertSame(self.unrendered_targets(out), ["src/*.py"] + self.a_run_targets(files))
        self.assertSame(out["allowed"], self.want_task_a_first_file_only())
        # 변경 기록은 통째로 빠진다 (앞부분이 규칙이 못 되면 대상의 Edit 규칙도 내지 않는다)
        self.assertNotIn(A_LOG, out["allowed"])
        self.assertNoRuleWith(out, "impl-diff")
        self.assertNoRuleWith(out, "git commit")
        self.assertNotIn("Bash(git add alpha_mod_7731.py src/*.py)", out["allowed"])
        self.assertNotIn("Bash(git add alpha_mod_7731.py)", out["allowed"])
        self.assertIn(ADD_WORK_RULE, out["allowed"])  # 다른 항목의 규칙은 그대로다
        for rule in REVIEW_GUARD_RULES + GIT_READ_RULES:
            self.assertIn(rule, out["allowed"])

    def test_c5_write_path_with_paren_backslash_or_bang_segment_is_unrendered(self):
        odd_paths = {
            "여는 괄호와 닫는 괄호": "lib/odd(1)_3158.py",
            "닫는 괄호만": "lib/odd)_3158.py",
            "여는 괄호만": "lib/odd(_3158.py",
            "역슬래시": "lib\\odd_3158.py",
            "!로 시작하는 마디 (맨 앞)": "!odd_3158/x.py",
            "!로 시작하는 마디 (가운데)": "lib/!odd_3158.py",
        }
        for label, path in odd_paths.items():
            files = ["alpha_mod_7731.py", path]
            self.set_tasks(changed_task(TASK_A, allowed_files=files), TASK_B)
            out = self.task_claude("01", "--commit-message", MESSAGE)
            item = self.assertUnrendered(out, path)
            self.assertEqual((item["who"], item["kind"]), ("implementer", "write"), label)
            self.assertNotIn("Edit(./%s)" % path, out["allowed"], label)
            self.assertNotIn("Edit(/%s)" % path, out["allowed"], label)  # 슬래시가 없는 경로(역슬래시)의 꼴로도 없다
            self.assertNoRuleWith(out, "3158")
            # 그 파일 낱말이 든 명령 셋도 규칙이 못 된다. 나머지는 그대로다
            self.assertSame(self.unrendered_targets(out), [path] + self.a_run_targets(files), label)
            self.assertSame(out["allowed"], self.want_task_a_first_file_only(), label)

    # --- 파이프와 리디렉션 ---
    def test_c5_review_guard_pipes_become_five_rules_and_no_whole_pipe_rule(self):
        for task_id, args in (("01", ("--commit-message", MESSAGE)), ("02", ())):
            out = self.task_claude(task_id, *args)
            for rule in ("Bash(git diff HEAD)", "Bash(shasum)", "Bash(git status --porcelain)",
                         "Bash(git ls-files -o --exclude-standard -z)", "Bash(xargs -0 shasum)"):
                self.assertEqual(out["allowed"].count(rule), 1, rule)
            for rule in WHOLE_PIPE_RULES:
                self.assertNotIn(rule, out["allowed"])
            self.assertNoRuleWith(out, "|")
            guards = [e["target"] for e in out["entries"] if e["kind"] == "run" and "|" in e["target"]]
            self.assertEqual(len(guards), 2, guards)  # 파이프가 든 명령 둘이 목록에 있고, 둘 다 규칙이 됐다
            for target in guards:
                self.assertNotIn(target, self.unrendered_targets(out))

    def test_c5_diff_log_redirect_becomes_a_bash_rule_and_an_edit_rule_of_the_log(self):
        out = self.task_claude("01", "--commit-message", MESSAGE)
        self.assertEqual(out["allowed"].count("Bash(git diff HEAD -- alpha_mod_7731.py tests/test_alpha_7731.py)"), 1)
        self.assertEqual(out["allowed"].count("Edit(./.harness/artifacts/work/w1/logs/01-impl-diff.log)"), 1)
        self.assertNotIn(A_WHOLE_DIFF, out["allowed"])
        self.assertNoRuleWith(out, ">")
        self.assertNoRuleWith(out, "02-impl-diff")
        diff_log = ["git", "diff", "HEAD", "--", *TASK_A["allowed_files"], ">", WORK_DIR + "/logs/01-impl-diff.log"]
        self.assertIn(diff_log, [e["target"] for e in out["entries"]])  # 중립 목록에서는 실행 항목 하나 그대로다
        self.assertNotIn(diff_log, self.unrendered_targets(out))
        other = self.task_claude("02")
        self.assertEqual(other["allowed"].count(B_DIFF), 1)
        self.assertEqual(other["allowed"].count("Edit(./.harness/artifacts/work/w1/logs/02-impl-diff.log)"), 1)
        self.assertNoRuleWith(other, "01-impl-diff")

    # --- 낱말의 글자 ---
    def test_c5_words_of_safe_characters_are_verbatim_and_words_with_spaces_are_single_quoted(self):
        self.set_contract(aux=[
            ["lint-tool-5521", ".", "--max-line-length=88", "--select=E1,W2", "user@host:/srv", "50%", "a+b", "한글_낱말"],
            ["type-check-8834", "--config", "conf dir/x.toml"],
        ])
        self.set_tasks(TASK_A, changed_task(TASK_B, check_args=["tests/test_beta_9942.py", "-k", "trim_9942 or pad_9942"]))
        out = self.task_claude("02", "--commit-message", MESSAGE)
        self.assertIn("Bash(lint-tool-5521 . --max-line-length=88 --select=E1,W2 user@host:/srv 50% a+b 한글_낱말)",
                      out["allowed"])
        self.assertIn("Bash(type-check-8834 --config 'conf dir/x.toml')", out["allowed"])
        self.assertNotIn("Bash(type-check-8834 --config conf dir/x.toml)", out["allowed"])
        self.assertIn(self.pytest_rule("tests/test_beta_9942.py -k 'trim_9942 or pad_9942'"), out["allowed"])
        self.assertNotIn(self.pytest_rule("tests/test_beta_9942.py -k trim_9942 or pad_9942"), out["allowed"])
        self.assertEqual(out["unrendered"], [])

    def test_c5_commit_message_of_safe_characters_is_verbatim_and_with_spaces_is_single_quoted(self):
        tail = " -- alpha_mod_7731.py tests/test_alpha_7731.py .harness/artifacts/work/w1)"
        cases = {
            "wip": "Bash(git commit -m wip" + tail,
            "feat/needs:v1.2,+a=b@c%": "Bash(git commit -m feat/needs:v1.2,+a=b@c%" + tail,
            "권한_목록": "Bash(git commit -m 권한_목록" + tail,
            "feat: 권한 목록": "Bash(git commit -m 'feat: 권한 목록'" + tail,
            "feat: 알파 기능": A_COMMIT,
            "a  b": "Bash(git commit -m 'a  b'" + tail,  # 낱말 안의 빈칸은 글자 그대로다
        }
        for message, rule in cases.items():
            out = self.task_claude("01", "--commit-message", message)
            self.assertSame(out["allowed"], self.want_task_a(commit=rule), message)
            self.assertEqual(len([r for r in out["allowed"] if r.startswith("Bash(git commit")]), 1, message)
            self.assertEqual(out["unrendered"], [], message)

    # --- unrendered로 가는 커밋 ---
    def test_c5_commit_message_with_closing_paren_is_unrendered_with_reason_and_nothing_else_changes(self):
        for message in CLOSING_PAREN_TEXTS:
            out = self.task_claude("01", "--commit-message", message)
            item = self.assertUnrendered(out, self.a_commit_target(message), "닫는 괄호")
            self.assertEqual((item["who"], item["kind"]), ("conductor", "run"), message)
            self.assertSame(self.unrendered_targets(out), [self.a_commit_target(message)], message)
            self.assertNoRuleWith(out, "git commit")
            self.assertSame(out["allowed"], self.want_task_a(commit=None), message)  # 커밋 규칙만 빠진다

    def test_c5_commit_without_message_is_unrendered_with_reason_and_slot_rule_is_not_allowed(self):
        for args in ((), ("--commit-message", "")):
            out = self.task_claude("01", *args)
            self.assertUnrendered(out, self.a_commit_target(MESSAGE_SLOT), "커밋 메시지를 받지 못함")
            self.assertSame(self.unrendered_targets(out), [self.a_commit_target(MESSAGE_SLOT)], args)
            self.assertNotIn(A_COMMIT_SLOT, out["allowed"], args)
            self.assertNoRuleWith(out, "git commit")
            self.assertSame(out["allowed"], self.want_task_a(commit=None), args)

    def test_c5_commit_message_with_shell_characters_quotes_or_glob_characters_is_unrendered(self):
        for label, message in UNSAFE_TEXTS.items():
            out = self.task_claude("01", "--commit-message", message)
            self.assertUnrendered(out, self.a_commit_target(message))
            self.assertSame(self.unrendered_targets(out), [self.a_commit_target(message)], label)
            self.assertNoRuleWith(out, "git commit")
            self.assertSame(out["allowed"], self.want_task_a(commit=None), label)

    # --- unrendered로 가는 그 밖의 명령 ---
    def test_c5_check_args_with_shell_glob_or_paren_characters_make_only_the_test_command_unrendered(self):
        bad_words = dict(UNSAFE_TEXTS, **{
            "닫는 괄호": "f(x)",
            "테스트 이름의 대괄호": "tests/test_alpha_7731.py::test_x[case1]",
            "글롭": "tests/*.py",
        })
        for label, word in bad_words.items():
            args = ["tests/test_alpha_7731.py", word]
            self.set_tasks(changed_task(TASK_A, check_args=args), TASK_B)
            out = self.task_claude("01", "--commit-message", MESSAGE)
            command = [sys.executable, "-m", "pytest", *args]
            item = self.assertUnrendered(out, command)
            self.assertEqual((item["who"], item["kind"]), ("implementer", "run"), label)
            self.assertSame(self.unrendered_targets(out), [command], label)
            self.assertNoRuleWith(out, "pytest")
            want = [r for r in self.want_task_a() if r != self.pytest_rule("tests/test_alpha_7731.py")]
            self.assertSame(out["allowed"], want, label)

    def test_c5_allowed_files_with_shell_character_make_add_diff_log_and_commit_unrendered(self):
        files = ["alpha_mod_7731.py", "a;b_3158.py"]
        self.set_tasks(changed_task(TASK_A, allowed_files=files), TASK_B)
        out = self.task_claude("01", "--commit-message", MESSAGE)
        self.assertSame(self.unrendered_targets(out, "run"), self.a_run_targets(files))
        self.assertEqual(self.rules_with(out, "3158", prefix="Bash("), [])
        self.assertNotIn("Bash(git add alpha_mod_7731.py a)", out["allowed"])
        self.assertNotIn("Bash(git add alpha_mod_7731.py)", out["allowed"])
        self.assertNotIn(A_LOG, out["allowed"])
        # 그 파일의 쓰기 규칙이 나오는지는 여기서 정하지 않는다. 나머지는 그대로다
        # (맨 위의 이름이라 나온다면 Edit(/a;b_3158.py)다. 예전 꼴 Edit(./a;b_3158.py)는 나오면 아래에서 넘친다)
        rest = [r for r in out["allowed"] if r != "Edit(/a;b_3158.py)"]
        self.assertSame(rest, self.want_task_a_first_file_only())

    def test_c5_pipe_given_as_an_allowed_file_is_not_split_into_rules(self):
        files = ["alpha_mod_7731.py", "|", "evil_cmd_3158"]
        self.set_tasks(changed_task(TASK_A, allowed_files=files), TASK_B)
        out = self.task_claude("01", "--commit-message", MESSAGE)
        self.assertSame(self.unrendered_targets(out, "run"), self.a_run_targets(files))
        for cut in ("Bash(git add alpha_mod_7731.py)", "Bash(evil_cmd_3158)",
                    "Bash(git diff HEAD -- alpha_mod_7731.py)",
                    "Bash(git commit -m 'feat: 알파 기능' -- alpha_mod_7731.py)",
                    "Bash(evil_cmd_3158 .harness/artifacts/work/w1)", A_LOG):
            self.assertNotIn(cut, out["allowed"])
        self.assertEqual(self.rules_with(out, "evil_cmd_3158", prefix="Bash("), [])
        # 원소 "|"와 "evil_cmd_3158"의 쓰기 규칙이 나오는지는 여기서 정하지 않는다. 나머지는 그대로다
        # (둘 다 맨 위의 이름이라 나온다면 Edit(/...) 꼴이다. 예전 꼴 Edit(./...)는 나오면 아래에서 넘친다)
        rest = [r for r in out["allowed"] if r not in ("Edit(/|)", "Edit(/evil_cmd_3158)")]
        self.assertSame(rest, self.want_task_a_first_file_only())

    def test_c5_redirect_given_as_an_allowed_file_is_not_split_into_rules(self):
        files = ["alpha_mod_7731.py", ">", "evil_out_3158.txt"]
        self.set_tasks(changed_task(TASK_A, allowed_files=files), TASK_B)
        out = self.task_claude("01", "--commit-message", MESSAGE)
        self.assertSame(self.unrendered_targets(out, "run"), self.a_run_targets(files))
        for cut in ("Bash(git add alpha_mod_7731.py)", "Bash(git diff HEAD -- alpha_mod_7731.py)",
                    "Bash(git commit -m 'feat: 알파 기능' -- alpha_mod_7731.py)", A_LOG):
            self.assertNotIn(cut, out["allowed"])
        self.assertEqual(self.rules_with(out, "evil_out_3158", prefix="Bash("), [])
        rest = [r for r in out["allowed"] if r not in ("Edit(/>)", "Edit(/evil_out_3158.txt)")]
        self.assertSame(rest, self.want_task_a_first_file_only())

    def test_c5_pipe_or_redirect_given_in_check_args_is_not_split_into_rules(self):
        for word, tail in (("|", "evil_cmd_3158"), (">", "evil_out_3158.txt")):
            args = ["tests/test_alpha_7731.py", word, tail]
            self.set_tasks(changed_task(TASK_A, check_args=args), TASK_B)
            out = self.task_claude("01", "--commit-message", MESSAGE)
            self.assertSame(self.unrendered_targets(out), [[sys.executable, "-m", "pytest", *args]], word)
            self.assertNotIn(self.pytest_rule("tests/test_alpha_7731.py"), out["allowed"], word)  # 그 자리에서 잘린 규칙
            self.assertNoRuleWith(out, "3158")  # Bash(evil_cmd_3158)도 evil_out_3158.txt의 Edit 규칙(어느 꼴이든)도 없다
            want = [r for r in self.want_task_a() if r != self.pytest_rule("tests/test_alpha_7731.py")]
            self.assertSame(out["allowed"], want, word)

    def test_c5_aux_command_with_shell_words_is_unrendered_and_the_other_aux_command_is_a_rule(self):
        bad_commands = [
            ["lint-tool-5521", ".", "&&", "evil_cmd_3158"],
            ["lint-tool-5521", ".", ";", "evil_cmd_3158"],
            ["lint-tool-5521", "|", "evil_cmd_3158"],
            ["lint-tool-5521", ">", "evil_out_3158.txt"],
            ["lint-tool-5521", "$(evil_cmd_3158)"],
            ["lint-tool-5521", "src_3158/*.py"],
            ["lint-tool-5521", "--name=f(x)_3158"],
        ]
        for bad in bad_commands:
            self.set_contract(aux=[bad, ["fmt-ok-1", "."]])
            out = self.task_claude("01", "--commit-message", MESSAGE)
            item = self.assertUnrendered(out, bad)
            self.assertEqual((item["who"], item["kind"]), ("conductor", "run"), bad)
            self.assertSame(self.unrendered_targets(out), [bad], bad)
            self.assertNoRuleWith(out, "lint-tool-5521")  # Bash(lint-tool-5521 .)처럼 그 자리에서 잘린 규칙이 없다
            self.assertNoRuleWith(out, "3158")
            self.assertSame(out["allowed"], self.want_task_a() + ["Bash(fmt-ok-1 .)"], bad)

    def test_c5_closing_paren_in_a_check_arg_or_an_aux_word_is_unrendered_with_the_closing_paren_reason(self):
        for word in ("f(x)", "x)", "tests/test_alpha_7731.py::test_x(1)"):
            args = ["tests/test_alpha_7731.py", word]
            self.set_tasks(changed_task(TASK_A, check_args=args), TASK_B)
            out = self.task_claude("01", "--commit-message", MESSAGE)
            command = [sys.executable, "-m", "pytest", *args]
            self.assertUnrendered(out, command, "닫는 괄호")
            self.assertSame(self.unrendered_targets(out), [command], word)
            self.assertNoRuleWith(out, "pytest")
        self.set_tasks(TASK_A, TASK_B)
        for word in ("--name=f(x)_3158", "x)_3158", "f(x)"):
            bad = ["lint-tool-5521", word]
            self.set_contract(aux=[bad, ["fmt-ok-1", "."]])
            out = self.task_claude("01", "--commit-message", MESSAGE)
            self.assertUnrendered(out, bad, "닫는 괄호")
            self.assertSame(self.unrendered_targets(out), [bad], word)
            self.assertNoRuleWith(out, "lint-tool-5521")
            self.assertSame(out["allowed"], self.want_task_a() + ["Bash(fmt-ok-1 .)"], word)

    def test_c5_non_pytest_contract_command_with_shell_or_paren_words_makes_the_test_command_unrendered(self):
        rest = [r for r in self.want_task_a() if r != self.pytest_rule("tests/test_alpha_7731.py")]
        self.assertEqual(len(rest), 22)
        self.use_jest_contract()  # 안전한 글자만 든 command면 테스트 명령이 규칙이 된다
        out = self.task_claude("01", "--commit-message", MESSAGE)
        self.assertSame(out["allowed"], rest + ["Bash(run-product-tests-4417 --ci tests/test_alpha_7731.py)"])
        self.assertEqual(out["unrendered"], [])
        bad_commands = {
            "낱말 |": [JEST_COMMAND, "|", "evil_cmd_3158"],
            "낱말 ;": [JEST_COMMAND, ";", "evil_cmd_3158"],
            "낱말 속의 |": [JEST_COMMAND, "a|evil_cmd_3158"],
            "낱말 속의 ;": [JEST_COMMAND, "a;evil_cmd_3158"],
            "괄호로 싼 낱말": [JEST_COMMAND, "(evil_cmd_3158)"],
            "낱말 속의 괄호": [JEST_COMMAND, "--name=f(x)_3158"],
            "명령 이름의 괄호": ["run(1)_3158", "--ci"],
        }
        for label, command in bad_commands.items():
            self.use_jest_contract(command)
            out = self.task_claude("01", "--commit-message", MESSAGE)
            target = [*command, "tests/test_alpha_7731.py"]
            item = self.assertUnrendered(out, target, "닫는 괄호" if ")" in "".join(command) else None)
            self.assertEqual((item["who"], item["kind"]), ("implementer", "run"), label)
            self.assertSame(self.unrendered_targets(out), [target], label)
            # Bash(run-product-tests-4417)처럼 그 자리에서 잘린 규칙도, 잘린 뒤쪽의 규칙도 없다
            self.assertNoRuleWith(out, JEST_COMMAND)
            self.assertNoRuleWith(out, "3158")
            self.assertNotIn("Bash(evil_cmd_3158 tests/test_alpha_7731.py)", out["allowed"], label)
            self.assertSame(out["allowed"], rest, label)  # 테스트 명령의 규칙만 없다

    def test_c5_task_number_with_a_shell_character_makes_every_command_holding_it_unrendered(self):
        # 번호가 낱말로 든 하네스 명령 여섯과 변경 기록 뜨기(그 규칙 둘)가 빠진 나머지
        rest = (A_EDITS + [INDEX_RULE, self.pytest_rule("tests/test_alpha_7731.py")]
                + GIT_READ_RULES + REVIEW_GUARD_RULES + [A_ADD, ADD_WORK_RULE, A_COMMIT])
        self.assertEqual(len(rest), 15)
        cases = (
            # 번호, 규칙에 없어야 하는 글자, 그 자리에서 자르거나 그대로 이으면 나오는 규칙
            ("0;1", ";", [self.hb_rule("done --work w1 --task 0"), "Bash(1)", "Bash(1 --phase red)",
                          self.hb_rule("done --work w1 --task 0;1"), self.hb_rule("done --work w1 --task '0;1'")]),
            ("|", "|", [self.hb_rule("done --work w1 --task"), "Bash(--phase red)", "Bash(--phase before)",
                        self.hb_rule("done --work w1 --task |"), self.hb_rule("done --work w1 --task '|'")]),
        )
        for task_id, char, cuts in cases:
            self.set_tasks(changed_task(TASK_A, id=task_id), TASK_B)
            out = self.task_claude(task_id, "--commit-message", MESSAGE)
            self.assertSame(self.unrendered_targets(out), self.a_number_targets(task_id), task_id)
            self.assertEqual({(u["who"], u["kind"]) for u in out["unrendered"]}, {("conductor", "run")}, task_id)
            self.assertNoRuleWith(out, char)
            self.assertNoRuleWith(out, "--task")
            self.assertNoRuleWith(out, "--phase")
            self.assertNoRuleWith(out, "impl-diff")
            for cut in cuts:
                self.assertNotIn(cut, out["allowed"], task_id)
            self.assertNotIn(A_DIFF, out["allowed"], task_id)  # 변경 기록은 통째로 빠진다
            self.assertSame(out["allowed"], rest, task_id)

    def test_c5_task_number_with_a_space_is_quoted_and_its_diff_log_is_unrendered(self):
        self.set_tasks(changed_task(TASK_A, id="0 1"), TASK_B)
        out = self.task_claude("0 1", "--commit-message", MESSAGE)
        diff_log = ["git", "diff", "HEAD", "--", *TASK_A["allowed_files"], ">", WORK_DIR + "/logs/0 1-impl-diff.log"]
        # 리디렉션의 대상이 안전한 글자만 든 낱말이 아니면 그 명령은 규칙이 못 된다
        self.assertSame(self.unrendered_targets(out), [diff_log])
        self.assertNotIn(A_DIFF, out["allowed"])
        self.assertNoRuleWith(out, "impl-diff")
        self.assertIn(self.hb_rule("done --work w1 --task '0 1'"), out["allowed"])
        self.assertNotIn(self.hb_rule("done --work w1 --task 0 1"), out["allowed"])
        want = (A_EDITS + [INDEX_RULE, self.pytest_rule("tests/test_alpha_7731.py")] + self.task_hb_rules("'0 1'")
                + GIT_READ_RULES + REVIEW_GUARD_RULES + [A_ADD, ADD_WORK_RULE, A_COMMIT])
        self.assertSame(out["allowed"], want)

    def test_c5_work_name_with_a_space_is_quoted_so_the_add_rule_is_not_a_whole_repo_add(self):
        out = self.claude("plan", work="w1 .")
        bash = [r for r in out["allowed"] if r.startswith("Bash(")]
        self.assertSame(bash, ["Bash(git add '.harness/artifacts/work/w1 .')",
                               self.hb_rule("preflight --work 'w1 .'")])
        self.assertNotIn("Bash(git add .harness/artifacts/work/w1 .)", out["allowed"])
        self.assertSame(self.unrendered_targets(out, "run"),
                        [["git", "switch", "-c", "<작업 브랜치>"], ["git", "commit", "-m", "<커밋 메시지>"]])

    def test_c5_work_name_with_shell_character_or_paren_gives_no_bash_rule(self):
        out = self.claude("plan", work="w;x")
        self.assertEqual([r for r in out["allowed"] if r.startswith("Bash(")], [])
        self.assertEqual(len(self.unrendered_targets(out, "run")), 4, out["unrendered"])
        self.assertUnrendered(out, ["git", "add", WORK_ROOT + "/w;x"])
        self.assertUnrendered(out, self.hb_words("preflight", work="w;x"))
        out = self.claude("plan", work="w(1)")  # 경로에 괄호가 들면 쓰기도 규칙이 못 된다
        self.assertEqual(out["allowed"], [])
        self.assertEqual(len(out["unrendered"]), len(out["entries"]))
        self.assertEqual(len(out["entries"]), 8)

    def test_c5_work_name_that_is_a_pipe_is_not_split_into_rules(self):
        out = self.claude("plan", work="|")  # 이름 검사를 지나는 이름이다 (폴더 이름 하나)
        add = ["git", "add", WORK_ROOT + "/|"]
        preflight = self.hb_words("preflight", work="|")
        self.assertEqual(preflight[-2:], ["--work", "|"])  # 이름이 명령의 마지막 낱말로 통째로 든다
        self.assertIn(preflight, [e["target"] for e in out["entries"]])
        for target in (add, preflight):
            item = self.assertUnrendered(out, target)
            self.assertEqual((item["who"], item["kind"]), ("conductor", "run"), target)
        self.assertSame(self.unrendered_targets(out, "run"), [
            ["git", "switch", "-c", "<작업 브랜치>"], add, ["git", "commit", "-m", "<커밋 메시지>"], preflight])
        # 이름의 자리에서 잘린 규칙도, 이름을 그대로 잇거나 따옴표로 싼 규칙도 없다
        for cut in (self.hb_rule("preflight --work"), self.hb_rule("preflight --work |"),
                    self.hb_rule("preflight --work '|'"), "Bash(git add .harness/artifacts/work/)",
                    "Bash(git add .harness/artifacts/work/|)", "Bash(git add '.harness/artifacts/work/|')"):
            self.assertNotIn(cut, out["allowed"])
        self.assertEqual([r for r in out["allowed"] if r.endswith(" --work)")], [])
        self.assertNoRuleWith(out, "preflight")
        self.assertNoRuleWith(out, "git add")
        self.assertEqual([r for r in out["allowed"] if r.startswith("Bash(")], [])
        # 같은 단계에서 이름이 안전한 글자뿐이면 두 명령은 규칙이 된다 (이름 때문에 빠진 것이다)
        usual = self.claude("plan")
        self.assertIn(self.hb_rule("preflight --work w1"), usual["allowed"])
        self.assertIn(ADD_WORK_RULE, usual["allowed"])

    # --- 보조 AI 항목, 겹친 규칙 ---
    def test_c5_agent_entries_are_neither_allowed_nor_unrendered_and_show_only_as_the_agent_tool(self):
        out = self.task_claude("01", "--commit-message", MESSAGE)
        agents = [e["target"] for e in out["entries"] if e["kind"] == "agent"]
        self.assertSame(agents, ["hb:implementer", "hb:reviewer"])
        self.assertNoRuleWith(out, "Agent")
        self.assertNoRuleWith(out, "hb:")
        self.assertEqual([u for u in out["unrendered"] if u["kind"] == "agent" or u["target"] in agents], [])
        self.assertEqual(out["tools"].count("Agent"), 1, out["tools"])
        self.assertEqual([r for r in out["allowed"] if r.startswith("Skill")], [])

    def test_c5_same_rule_from_two_entries_is_listed_once(self):
        self.set_contract(aux=[["lint-tool-5521", "."], ["lint-tool-5521", "."], ["git", "status"], ["shasum"]])
        out = self.task_claude("01", "--commit-message", MESSAGE)
        runs = [e["target"] for e in out["entries"] if e["kind"] == "run"]
        self.assertEqual(runs.count(["lint-tool-5521", "."]), 2, runs)  # 중립 목록에는 두 번 그대로다
        self.assertEqual(runs.count(["git", "status"]), 2, runs)
        for rule in ("Bash(lint-tool-5521 .)", "Bash(git status)", "Bash(shasum)"):
            self.assertEqual(out["allowed"].count(rule), 1, rule)
        self.assertSame(out["allowed"], self.want_task_a() + ["Bash(lint-tool-5521 .)"])
        self.assertEqual(out["unrendered"], [])

    # --- summary ---
    def test_c5_summary_is_one_line_with_the_rule_count_and_the_unrendered_count(self):
        for stage, args in self.STAGE_CALLS:
            out = self.claude(stage, *args)
            self.assertIsInstance(out.get("summary"), str, (stage, args))
            self.assertTrue(out["summary"].strip(), (stage, args))
            self.assertNotIn("\n", out["summary"], (stage, args))
            self.assertIn(len(out["allowed"]), numbers(out["summary"]), (stage, args, out["summary"]))
            self.assertIn(len(out["unrendered"]), numbers(out["summary"]), (stage, args, out["summary"]))

    def test_c5_summary_numbers_are_the_rule_count_and_unrendered_count_and_not_the_entry_counts(self):
        good = [["aux-ok-%d" % n, "."] for n in range(1, 6)]
        bad = [["aux-bad-%d" % n, "a;b"] for n in range(1, 5)]
        self.set_contract(aux=good + bad)
        args = ("--task", "01", "--commit-message", MESSAGE)
        plain = self.plain("dev", *args)
        out = self.claude("dev", *args)
        self.assertEqual((len(out["allowed"]), len(out["unrendered"])), (28, 4))
        # 주지 않았을 때의 summary(항목 수, 쓰기 수, 실행 수)에는 이 두 수가 없다. 그래서 있으면 새로 적힌 것이다
        self.assertNotIn(28, numbers(plain["summary"]), plain["summary"])
        self.assertNotIn(4, numbers(plain["summary"]), plain["summary"])
        self.assertIn(28, numbers(out["summary"]), out["summary"])
        self.assertIn(4, numbers(out["summary"]), out["summary"])
        self.assertNotIn("\n", out["summary"])

    # --- 아무것도 만들거나 고치지 않는다 ---
    def test_c5_format_claude_leaves_repo_files_and_git_state_unchanged(self):
        self.write("alpha_mod_7731.py", "def add(a, b):\n    return a + b\n\n# 커밋하지 않은 변경\n")
        self.write("untracked_3158.txt", "새 파일\n")
        self.set_contract(aux=[["lint-tool-5521", "."], ["lint-tool-5521", "a;b"]])
        before = (self.repo_tree(), self.git_state())
        for stage, args in self.STAGE_CALLS:
            self.claude(stage, *args)
        self.claude("plan", work="brand-new-7")  # 없는 작업 폴더를 만들지 않는다
        rc, out = self.needs("dev", "--task", "09", "--format", "claude")
        self.assertStop(rc, out)
        after = (self.repo_tree(), self.git_state())
        self.assertEqual(sorted(after[0][0]), sorted(before[0][0]))  # 파일 목록
        self.assertEqual(after[0][1], before[0][1])  # 폴더 목록
        self.assertEqual(after[0][0], before[0][0])  # 파일 내용
        self.assertEqual(after[1], before[1])  # 커밋, 브랜치, 인덱스, git status --porcelain
        self.assertFalse(os.path.exists(os.path.join(self.root, WORK_DIR, "logs")))  # 변경 기록도 뜨지 않는다
        self.assertFalse(os.path.exists(os.path.join(self.root, WORK_ROOT, "brand-new-7")))

    # --- 멈춤은 그대로 멈춤이다 ---
    def test_c5_stop_cases_still_stop_with_format_claude_and_give_no_rules(self):
        self.task_claude("01")  # 멈추지 않는 경우에는 낸다
        stops = {
            "없는 할 일 번호": ("dev", ("--task", "09"), WORK),
            "계획 단계에 --task": ("plan", ("--task", "01"), WORK),
            "평가 단계에 --task": ("eval", ("--task", "01"), WORK),
            "작업 폴더가 없는 평가": ("eval", (), "brand-new-7"),
            "작업 이름이 폴더 이름 하나가 아님": ("plan", (), "../.."),
        }
        for label, (stage, args, work) in stops.items():
            rc, out = self.needs(stage, *args, "--format", "claude", work=work)
            self.assertStop(rc, out, label)
            self.assertFalse(out.get("allowed"), (label, out))
        self.set_contract(aux="lint-all-5521 .")
        rc, out = self.needs("dev", "--task", "01", "--format", "claude")
        self.assertStop(rc, out, "모양이 틀린 aux")
        self.assertIn("aux", out["reason"], out)
        self.assertFalse(out.get("allowed"), out)


class NeedsGrantedCase(NeedsClaudeBase):
    """C6: --granted로 받은 규칙들을 allowed와 글자 그대로 견준다."""

    TASK_ARGS = ("--task", "01", "--commit-message", MESSAGE)

    def assertGrantOk(self, rc, out, note=None):
        self.assertEqual((rc, out.get("verdict")), (0, "ok"), (note, out))
        self.assertEqual((out.get("missing"), out.get("extra")), ([], []), (note, out))

    def assertGrantStop(self, rc, out, missing, extra, note=None):
        """멈추고, 빠진 규칙과 넘친 규칙이 이름으로 꼭 맞게 나온다. 두 칸은 없는 쪽도 빈 목록으로 있다."""
        self.assertStop(rc, out, note)
        for key in ("missing", "extra"):
            self.assertIsInstance(out.get(key), list, (note, key, out))
            self.assertEqual(len(out[key]), len(set(out[key])), (note, key, out))
        self.assertEqual({"missing": sorted(out["missing"]), "extra": sorted(out["extra"])},
                         {"missing": sorted(missing), "extra": sorted(extra)}, note)

    def task_granted(self, rules, *args):
        return self.granted("dev", rules, *(args or self.TASK_ARGS))

    # --- 꼭 맞음 ---
    def test_c6_granted_exactly_the_allowed_rules_is_ok_with_empty_missing_and_extra(self):
        want = self.want_task_a()  # 고정된 글자로 적은 23개
        rc, out = self.task_granted(want)
        self.assertGrantOk(rc, out)
        self.assertClaudeShape(out)
        self.assertSame(out["allowed"], want)
        self.assertEqual(out["entries"], self.plain("dev", *self.TASK_ARGS)["entries"])
        self.assertEqual(out["stage"], "dev")

    def test_c6_granted_in_another_order_and_with_a_rule_twice_is_still_ok(self):
        want = self.want_task_a()
        rc, out = self.task_granted(list(reversed(want)))
        self.assertGrantOk(rc, out, "순서를 뒤집음")
        rc, out = self.task_granted(want + [want[0], "Bash(shasum)", A_COMMIT])
        self.assertGrantOk(rc, out, "같은 규칙을 두 번")

    def test_c6_granted_exactly_is_ok_in_every_stage_even_when_some_entries_are_unrendered(self):
        calls = (("plan", ()), ("dev", ()), ("dev", ("--task", "02")), ("eval", ()), ("review", ()))
        for stage, args in calls:
            allowed = self.claude(stage, *args)["allowed"]
            rc, out = self.granted(stage, allowed, *args)
            self.assertGrantOk(rc, out, (stage, args))
        rc, out = self.granted("plan", [
            WORK_EDITS["spec"], INDEX_RULE, WORK_EDITS["tasks.json"], WORK_EDITS["tasks"],
            ADD_WORK_RULE, self.hb_rule("preflight --work w1")])
        self.assertGrantOk(rc, out, "계획 단계의 규칙을 글자로 적음")
        self.assertEqual(len(out["unrendered"]), 2, out)

    def test_c6_same_aux_command_twice_is_one_rule_to_grant(self):
        self.set_contract(aux=[["lint-tool-5521", "."], ["lint-tool-5521", "."]])
        want = self.want_task_a() + ["Bash(lint-tool-5521 .)"]
        rc, out = self.task_granted(want)
        self.assertGrantOk(rc, out, "한 번 줌")
        self.assertEqual(out["allowed"].count("Bash(lint-tool-5521 .)"), 1, out["allowed"])
        rc, out = self.task_granted(want + ["Bash(lint-tool-5521 .)"])
        self.assertGrantOk(rc, out, "두 번 줌")
        rc, out = self.task_granted(self.want_task_a())
        self.assertGrantStop(rc, out, ["Bash(lint-tool-5521 .)"], [], "주지 않음")

    # --- 규칙을 하나도 주지 않음 (--granted가 맨 끝에 값 없이 온다) ---
    def test_c6_granted_with_no_rules_is_compared_with_the_empty_set_and_every_allowed_rule_is_missing(self):
        want = self.want_task_a()
        self.assertEqual(len(want), 23)
        rc, out = self.task_granted([])
        self.assertNotEqual(rc, 0, out)  # 대조를 건너뛰고 ok를 내지 않는다
        self.assertEqual(out.get("verdict"), "stop", out)
        self.assertGrantStop(rc, out, want, [], "할 일 01")
        self.assertEqual(out["extra"], [])
        self.assertNotIn("entries", out)
        for stage, args in (("plan", ()), ("dev", ()), ("dev", ("--task", "02")), ("eval", ()), ("review", ())):
            allowed = self.claude(stage, *args)["allowed"]
            self.assertTrue(allowed, (stage, args))
            rc, out = self.granted(stage, [], *args)
            self.assertGrantStop(rc, out, allowed, [], (stage, args))

    def test_c6_granted_with_no_rules_is_ok_when_there_is_no_allowed_rule(self):
        listed = self.claude("plan", work="w(1)")  # 작업 이름에 괄호가 들어 여덟 항목이 모두 unrendered다
        self.assertEqual(listed["allowed"], [])
        rc, out = self.granted("plan", [], work="w(1)")
        self.assertGrantOk(rc, out)  # 빈 집합과 빈 집합이 꼭 맞는다. missing과 extra 두 칸이 빈 목록으로 있다
        self.assertClaudeShape(out)
        self.assertEqual(out["allowed"], [])
        self.assertEqual(out["entries"], listed["entries"])

    # --- 빠짐 ---
    def test_c6_each_rule_left_out_stops_and_is_named_in_missing(self):
        want = self.want_task_a()
        self.assertEqual(len(want), 23)
        for rule in want:
            rc, out = self.task_granted([r for r in want if r != rule])
            self.assertGrantStop(rc, out, [rule], [], rule)

    def test_c6_several_rules_left_out_are_all_named_in_missing(self):
        want = self.want_task_a()
        gone = [A_EDITS[0], A_LOG, "Bash(shasum)", A_COMMIT, self.hb_rule("done --work w1 --task 01")]
        rc, out = self.task_granted([r for r in want if r not in gone])
        self.assertGrantStop(rc, out, gone, [])

    # --- 넘침 ---
    def test_c6_extra_rule_alone_stops_with_nonzero_exit_and_is_named_in_extra(self):
        want = self.want_task_a()
        for rule in ("Bash(git push)", "Edit(./README.md)", "Edit(./tests/test_beta_9942.py)"):
            rc, out = self.task_granted(want + [rule])
            self.assertNotEqual(rc, 0, rule)  # 넘침만 있어도 종료 값이 0이 아니다
            self.assertEqual(out.get("verdict"), "stop", rule)
            self.assertGrantStop(rc, out, [], [rule], rule)

    def test_c6_extra_rule_given_twice_is_named_once(self):
        rc, out = self.task_granted(self.want_task_a() + ["Bash(git push)", "Bash(git push)"])
        self.assertGrantStop(rc, out, [], ["Bash(git push)"])
        self.assertEqual(out["extra"], ["Bash(git push)"])

    def test_c6_rules_that_are_never_allowed_are_extra(self):
        want = self.want_task_a()
        for rule in NEVER_ALLOWED + ["Agent(hb:reviewer)", "Skill(hb:plan)", "Bash", "Edit", "Write",
                                     "Write(./alpha_mod_7731.py)", "Bash(git diff HEAD | shasum)", A_WHOLE_DIFF]:
            rc, out = self.task_granted(want + [rule])
            self.assertGrantStop(rc, out, [], [rule], rule)
        rc, out = self.task_granted(want + NEVER_ALLOWED)
        self.assertGrantStop(rc, out, [], NEVER_ALLOWED, "띄우는 쪽이 주곤 하는 다섯")

    def test_c6_hand_written_rule_of_an_unrendered_entry_is_extra(self):
        # 커밋 메시지를 받지 못한 커밋을 자리 글자 그대로 적어 줌
        allowed = self.task_claude("01")["allowed"]
        self.assertSame(allowed, self.want_task_a(commit=None))
        rc, out = self.granted("dev", allowed + [A_COMMIT_SLOT], "--task", "01")
        self.assertGrantStop(rc, out, [], [A_COMMIT_SLOT], "자리 글자가 든 커밋")
        rc, out = self.granted("dev", allowed + [A_COMMIT], "--task", "01")
        self.assertGrantStop(rc, out, [], [A_COMMIT], "메시지를 주지 않고 메시지가 든 커밋 규칙을 줌")
        # 닫는 괄호가 든 커밋 메시지
        message = "fix(a): b"
        hand = "Bash(git commit -m 'fix(a): b' -- alpha_mod_7731.py tests/test_alpha_7731.py .harness/artifacts/work/w1)"
        rc, out = self.granted("dev", allowed + [hand], "--task", "01", "--commit-message", message)
        self.assertGrantStop(rc, out, [], [hand], "닫는 괄호")
        # 계획 단계의 브랜치 만들기와 커밋
        plan = self.claude("plan")["allowed"]
        hands = ["Bash(git switch -c <작업 브랜치>)", "Bash(git switch -c feat/w1)", "Bash(git commit -m <커밋 메시지>)"]
        rc, out = self.granted("plan", plan + hands)
        self.assertGrantStop(rc, out, [], hands, "계획 단계")

    # --- 빠짐과 넘침이 함께 ---
    def test_c6_missing_and_extra_together_stop_and_both_are_named(self):
        want = self.want_task_a()
        gone = ["Bash(git status --porcelain)", A_LOG]
        more = ["Bash(git push)", "Read"]
        rc, out = self.task_granted([r for r in want if r not in gone] + more)
        self.assertGrantStop(rc, out, gone, more)

    def test_c6_rules_of_another_task_do_not_match_this_task(self):
        ours, theirs = self.want_task_a(commit=None), self.want_task_b_without_commit()
        rc, out = self.granted("dev", theirs, "--task", "01")
        self.assertGrantStop(rc, out, [r for r in ours if r not in theirs], [r for r in theirs if r not in ours])
        self.assertIn(A_EDITS[0], out["missing"])
        self.assertIn(B_EDITS[0], out["extra"])
        self.assertNotIn(INDEX_RULE, out["missing"] + out["extra"])  # 두 할 일에 함께 있는 규칙은 어느 쪽도 아니다

    def test_c6_broad_rule_does_not_cover_a_narrow_rule(self):
        want = self.want_task_a()
        narrow = "Bash(git status --porcelain)"
        for broad in ("Bash(git status *)", "Bash", "Bash(*)", "Bash(git status:*)", "Bash(git:*)"):
            rc, out = self.task_granted([r for r in want if r != narrow] + [broad])
            self.assertGrantStop(rc, out, [narrow], [broad], broad)
        edits = [r for r in want if r.startswith("Edit(")]
        self.assertEqual(len(edits), 4)
        for broad in ("Edit", "Edit(./**)", "Edit(./*)", "Edit(/*)", "Write"):
            rc, out = self.task_granted([r for r in want if r not in edits] + [broad])
            self.assertGrantStop(rc, out, edits, [broad], broad)

    def test_c6_rules_are_compared_letter_for_letter(self):
        want = self.want_task_a()
        near = {
            "Bash(git status)": ["bash(git status)", "Bash(git  status)", "Bash(git status )", "Bash( git status)",
                                 "Bash(git status);"],
            # 맨 위의 파일: 예전 꼴(./)과 절대 경로 꼴(//)도 가까운 꼴일 뿐이다
            "Edit(/alpha_mod_7731.py)": ["Edit(alpha_mod_7731.py)", "Edit(./alpha_mod_7731.py)",
                                         "Edit(//alpha_mod_7731.py)", "Edit(/alpha_mod_7731.py )",
                                         "edit(/alpha_mod_7731.py)"],
            # 슬래시가 든 경로: ./ 꼴 그대로다
            "Edit(./tests/test_alpha_7731.py)": ["Edit(tests/test_alpha_7731.py)", "Edit(/tests/test_alpha_7731.py)",
                                                 "Edit(./tests/test_alpha_7731.py )",
                                                 "edit(./tests/test_alpha_7731.py)"],
            A_COMMIT: [A_COMMIT.replace("'", '"'), A_COMMIT.replace("'", ""),
                       A_COMMIT.replace("feat: 알파 기능", "feat: 알파  기능")],
        }
        for rule, others in near.items():
            self.assertIn(rule, want)
            for other in others:
                rc, out = self.task_granted([r for r in want if r != rule] + [other])
                self.assertGrantStop(rc, out, [rule], [other], other)

    # --- --format claude 없이 ---
    def test_c6_granted_without_format_claude_stops(self):
        want = self.want_task_a()
        for rules in (want, ["Bash(git status)"]):
            rc, out = self.needs("dev", *self.TASK_ARGS, "--granted", *rules)
            self.assertStop(rc, out, len(rules))
            self.assertNotEqual(out.get("verdict"), "ok")
        rc, out = self.needs("plan", "--granted", "Bash(git status)")
        self.assertStop(rc, out, "계획 단계")
        rc, out = self.task_granted(want)  # 같은 규칙을 --format claude와 함께 주면 ok다
        self.assertGrantOk(rc, out)
        # 규칙을 하나도 주지 않은 --granted도 준 것이다 (받은 값이 빈 목록이라고 주지 않은 것으로 보지 않는다)
        self.plain("dev", *self.TASK_ARGS)  # --granted가 없으면 목록을 낸다
        rc, out = self.needs("dev", *self.TASK_ARGS, "--granted")
        self.assertStop(rc, out, "개발 할 일 목록, 규칙 0개")
        self.assertNotEqual(rc, 0, out)
        self.assertEqual(out.get("verdict"), "stop", out)
        self.assertNotIn("entries", out)
        self.plain("plan")
        rc, out = self.needs("plan", "--granted")
        self.assertStop(rc, out, "계획 단계, 규칙 0개")
        self.assertNotEqual(rc, 0, out)
        self.assertEqual(out.get("verdict"), "stop", out)
        self.assertNotIn("entries", out)

    # --- --granted를 여러 번 ---
    def test_c6_rules_of_every_granted_option_are_put_together(self):
        want = self.want_task_a()
        self.assertEqual(len(want), 23)
        head = ("dev", *self.TASK_ARGS, "--format", "claude")
        # 넘치는 둘을 앞에, 꼭 맞는 전부를 뒤에 준다. 마지막 것만 남기면 ok가 되고, 처음 것만 남기면 23개가 missing이 된다
        rc, out = self.needs(*head, "--granted", "Read", "Glob", "--granted", *want)
        self.assertGrantStop(rc, out, [], ["Read", "Glob"], "넘치는 둘과 꼭 맞는 전부")
        self.assertEqual(out["missing"], [])
        self.assertEqual(sorted(out["extra"]), ["Glob", "Read"])
        # 꼭 맞는 규칙을 두 묶음으로 나눠 주면 합쳐서 꼭 맞는다
        first, second = want[:11], want[11:]
        self.assertEqual((len(first), len(second)), (11, 12))
        rc, out = self.needs(*head, "--granted", *first, "--granted", *second)
        self.assertGrantOk(rc, out, "두 묶음")
        self.assertClaudeShape(out)
        self.assertSame(out["allowed"], want)
        # 어느 한 묶음만으로는 맞지 않는다 (나눈 두 묶음이 모두 쓰였다)
        rc, out = self.task_granted(first)
        self.assertGrantStop(rc, out, second, [], "앞 묶음만")
        rc, out = self.task_granted(second)
        self.assertGrantStop(rc, out, first, [], "뒤 묶음만")

    # --- summary ---
    def test_c6_summary_after_exact_match_has_the_zero_counts_of_missing_and_extra(self):
        args = ("--task", "02")
        listed = self.claude("dev", *args)
        self.assertEqual(len(listed["unrendered"]), 1)
        rc, out = self.granted("dev", listed["allowed"], *args)
        self.assertGrantOk(rc, out)
        self.assertIsInstance(out.get("summary"), str, out)
        self.assertNotIn("\n", out["summary"], out)
        found = numbers(out["summary"])
        self.assertIn(len(out["allowed"]), found, out["summary"])
        self.assertIn(1, found, out["summary"])
        # 대조했으면 빠진 수 0과 넘친 수 0이 더 적힌다
        self.assertGreaterEqual(found.count(0), numbers(listed["summary"]).count(0) + 2, out["summary"])

    def test_c6_stop_text_has_the_counts_of_missing_and_extra_in_one_line(self):
        want = self.want_task_a()
        gone = GIT_READ_RULES + REVIEW_GUARD_RULES[:4]
        more = list(NEVER_ALLOWED)
        self.assertEqual((len(gone), len(more)), (7, 5))
        rc, out = self.task_granted([r for r in want if r not in gone] + more)
        self.assertGrantStop(rc, out, gone, more)
        # 수를 적는 칸은 summary이고, 멈춤에 summary를 내지 않으면 reason이다
        text = out["summary"] if "summary" in out else out["reason"]
        self.assertIsInstance(text, str, out)
        self.assertNotIn("\n", text, out)
        self.assertIn(7, numbers(text), text)
        self.assertIn(5, numbers(text), text)

    # --- 아무것도 만들거나 고치지 않는다 ---
    def test_c6_granted_leaves_repo_files_and_git_state_unchanged(self):
        self.write("alpha_mod_7731.py", "def add(a, b):\n    return a + b\n\n# 커밋하지 않은 변경\n")
        self.write("untracked_3158.txt", "새 파일\n")
        before = (self.repo_tree(), self.git_state())
        want = self.want_task_a()
        rc, out = self.task_granted(want)
        self.assertGrantOk(rc, out)
        rc, out = self.task_granted(want[1:] + ["Bash(git push)"])
        self.assertGrantStop(rc, out, [want[0]], ["Bash(git push)"])
        rc, out = self.needs("dev", *self.TASK_ARGS, "--granted", *want)
        self.assertStop(rc, out)
        after = (self.repo_tree(), self.git_state())
        self.assertEqual(sorted(after[0][0]), sorted(before[0][0]))
        self.assertEqual(after[0][1], before[0][1])
        self.assertEqual(after[0][0], before[0][0])
        self.assertEqual(after[1], before[1])


class NeedsTaskStopRegressionCase(NeedsClaudeBase):
    """앞 할 일에서 구현만 되고 테스트가 없던 멈춤 갈래 (--format 없이 부른다). 지금 구현으로 통과한다.

    할 일별 목록은 허용 규칙의 바탕이라, 할 일 목록과 검사 계약의 모양이 틀리면 목록을 내지 않고 멈춘다.
    경우마다 모양이 맞는 쪽은 목록을 낸다는 것을 함께 본다 (가짜 저장소가 틀려서 멈춘 것이 아님을 보인다).
    """

    def task_stops(self, task, label, *args):
        self.set_tasks(task, TASK_B)
        rc, out = self.needs("dev", "--task", task["id"], *args)
        self.assertStop(rc, out, label)
        rc, out = self.needs("dev", "--task", task["id"], "--commit-message", MESSAGE, *args)
        self.assertStop(rc, out, label)

    def task_lists(self, task, label):
        self.set_tasks(task, TASK_B)
        out = self.plain("dev", "--task", task["id"], "--commit-message", MESSAGE)
        self.assertEqual(set(out), PLAIN_KEYS, label)
        return out["entries"]

    # --- 할 일 번호 ---
    def test_c3_task_number_that_is_not_one_name_stops_even_when_the_task_list_has_it(self):
        entries = self.task_lists(changed_task(TASK_A, id="x1"), "이름 하나")
        self.assertIn(WORK_DIR + "/logs/x1-impl-diff.log", [e["target"][-1] for e in entries if e["kind"] == "run"])
        for bad in ("../01", "a/b", "", ".", "..", "a\\b", "*", "0?", "[1]"):
            self.task_stops(changed_task(TASK_A, id=bad), "번호 %r" % (bad,))

    def test_c3_empty_task_number_stops_when_the_task_list_does_not_have_it(self):
        self.task_lists(TASK_A, "있는 번호")
        rc, out = self.needs("dev", "--task", "")
        self.assertStop(rc, out)  # 빈 글도 할 일 목록을 달라고 부른 것이다. 시작할 때의 목록을 내지 않는다
        rc, out = self.needs("dev", "--task", "", "--commit-message", MESSAGE)
        self.assertStop(rc, out)

    # --- allowed_files, check_args의 모양 ---
    def test_c3_allowed_files_or_check_args_that_is_not_a_nonempty_list_of_nonempty_strings_stops(self):
        self.task_lists(TASK_A, "모양이 맞음")
        shapes = {
            "allowed_files": {
                "문자열": "alpha_mod_7731.py", "사전": {"a": "alpha_mod_7731.py"}, "숫자": 7, "null": None,
                "빈 목록": [], "원소가 숫자": ["alpha_mod_7731.py", 1], "원소가 null": ["alpha_mod_7731.py", None],
                "원소가 목록": [["alpha_mod_7731.py"]], "빈 글": ["alpha_mod_7731.py", ""],
            },
            "check_args": {
                "문자열": "tests/test_alpha_7731.py", "사전": {"a": "tests/test_alpha_7731.py"}, "숫자": 7,
                "null": None, "빈 목록": [], "원소가 숫자": ["tests/test_alpha_7731.py", 1],
                "원소가 null": ["tests/test_alpha_7731.py", None], "원소가 목록": [["tests/test_alpha_7731.py"]],
                "빈 글": ["tests/test_alpha_7731.py", ""],
            },
        }
        for key, values in shapes.items():
            self.assertEqual(len(values), 9, key)
            for label, value in values.items():
                self.task_stops(changed_task(TASK_A, **{key: value}), "%s: %s" % (key, label))
        self.task_lists(TASK_A, "모양이 맞는 것으로 되돌림")

    # --- allowed_files의 원소 ---
    def test_c3_allowed_file_that_is_an_option_outside_the_repo_the_work_folder_or_git_folder_stops(self):
        self.task_lists(TASK_A, "모양이 맞음")
        bad_paths = {
            "-로 시작": ["-rf", "--all", "-"],
            ":로 시작": [":(exclude)x.py", ":/", ":x.py"],
            "저장소 밖": ["../x", "..", "/etc/passwd", "a/../../x.py"],
            "저장소 전체": [".", "./", "a/.."],
            "작업 폴더를 품은 윗폴더": [".harness", ".harness/artifacts", ".harness/artifacts/work", ".harness/"],
            "작업 폴더 안": [WORK_DIR, WORK_DIR + "/INDEX.md", WORK_DIR + "/logs/x.log", WORK_DIR + "/tasks.json"],
            ".git 폴더": [".git", ".git/config", ".git/hooks/pre-commit"],
            "정리되지 않은 꼴": ["a/../b.py", "./a.py", "a//b.py", "lib/", "lib/./x.py"],
        }
        self.assertEqual(len(bad_paths), 8)
        for label, paths in bad_paths.items():
            for path in paths:
                for files in (["alpha_mod_7731.py", path], [path], [path, "tests/test_alpha_7731.py"]):
                    self.task_stops(changed_task(TASK_A, allowed_files=files), "%s: %r" % (label, files))
        # 다른 할 일의 틀린 경로는 이 할 일의 목록을 막지 않는다
        self.set_tasks(TASK_A, changed_task(TASK_B, allowed_files=["../x"]))
        out = self.plain("dev", "--task", "01")
        self.assertTrue(out["entries"])
        rc, out = self.needs("dev", "--task", "02")
        self.assertStop(rc, out)

    # --- pytest가 아닌 계약의 command ---
    def test_c3_empty_word_in_non_pytest_contract_command_stops_the_task_list_only(self):
        self.use_jest_contract()
        entries = self.task_lists(TASK_A, "모양이 맞는 command")
        self.assertIn([JEST_COMMAND, "--ci", "tests/test_alpha_7731.py"],
                      [e["target"] for e in entries if e["who"] == "implementer" and e["kind"] == "run"])
        for command in ([JEST_COMMAND, ""], ["", "--ci"], [JEST_COMMAND, "--ci", ""]):
            self.use_jest_contract(command)
            rc, out = self.needs("dev", "--task", "01")
            self.assertStop(rc, out, command)
            rc, out = self.needs("dev", "--task", "01", "--commit-message", MESSAGE)
            self.assertStop(rc, out, command)
            self.plain("dev")  # 시작할 때의 목록은 테스트 명령을 담지 않으므로 그대로 낸다

    # --- aux ---
    def test_c4_aux_null_stops_and_aux_empty_list_gives_the_list_without_aux_entries(self):
        without = self.task_lists(TASK_A, "aux 없음")
        self.set_contract(aux=None)
        rc, out = self.needs("dev", "--task", "01", "--commit-message", MESSAGE)
        self.assertStop(rc, out, "null")
        self.assertIn("aux", out["reason"], out)
        self.set_contract(aux=[])
        self.assertEqual(self.task_lists(TASK_A, "빈 목록"), without)

    # --- 작업 이름 ---
    def test_c3_work_name_that_is_not_one_folder_name_stops_for_a_task_list(self):
        # 틀린 이름이 가리키는 곳에도 할 일 목록을 둔다 (이름 검사가 없어지면 그 목록을 내게 되어 멈추지 않는다).
        # 차례로 "../../..", "../..", "..", "."과 "", "a/b"가 가리키는 폴더다
        for folder in (".", ".harness", ".harness/artifacts", WORK_ROOT, WORK_ROOT + "/a/b"):
            self.set_tasks(TASK_A, TASK_B, work_dir=folder)
            self.write(folder + "/INDEX.md", "# 진행표\n\n상태: 확정\n")
        self.plain("dev", "--task", "01")  # 폴더 이름 하나면 낸다
        for name in ("../../..", "../..", "..", ".", "", "a/b"):
            rc, out = self.needs("dev", "--task", "01", work=name)
            self.assertStop(rc, out, name)
            rc, out = self.needs("dev", "--task", "01", "--commit-message", MESSAGE, work=name)
            self.assertStop(rc, out, name)


if __name__ == "__main__":
    unittest.main()
