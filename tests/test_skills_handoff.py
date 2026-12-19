"""단계 문서, README, 실행기 문서에 권한 전달과 업무 전달 규칙(C7)이 적혀 있는지 보는 문서 내용 테스트.

tests/test_skills_setup_fix.py처럼 문서의 문장을 읽는다. 낱말이 문서 어딘가에 한 번 나온 것만으로 통과하지 않게
범위를 먼저 좁히고(절, 문단, 문장), 그 안에 핵심 낱말이 함께 있는지 본다. 문장 전체를 글자 그대로 고정하지 않는다.

범위를 가르는 법 (문서를 쓰는 쪽이 알아야 하는 것):

- 절: 제목 줄부터, 같거나 더 높은 수준의 다음 제목 앞까지다(아래 수준의 제목은 그 절에 든다).
  코드 울타리(```) 안의 '#' 줄은 제목으로 치지 않는다. 같은 이름의 절이 여럿이면("알려진 한계") 모두 합쳐 본다.
- 토막: 제목 줄부터 바로 다음 제목(수준을 가리지 않는다) 앞까지다. 아래 절은 다른 토막이다.
- 문단: 아래 넷 가운데 하나다. 핵심 낱말은 이 가운데 한 덩어리 안에 함께 있어야 한다. 제목 줄은 어느 문단에도 들지 않는다.
  1. 빈 줄로 가른 덩어리. 목록 아닌 줄로 시작하면 빈 줄 없이 바로 붙은 목록 줄도 같은 문단이다.
  2. 0열에서 시작하는 목록 항목 하나와 그 아래 들여 쓴 줄 전부(하위 항목, 빈 줄을 건넌 들여 쓴 줄 포함).
     0열 항목 여러 개로 나눠 적으면 서로 다른 문단이다.
  3. 0열에서 시작하는 표의 행 하나('|'로 시작하는 줄 하나). 표 전체가 아니다. 규칙을 표로 적으면 낱말이 한 행 안에 다 있어야 한다.
  4. 0열에서 시작하는 코드 울타리 하나. 단, ```markdown 울타리는 속을 다시 위 규칙으로 가른다(README의 운용 정책 틀).
- 표의 여러 행에 나눠 적어도 되는 것은 둘뿐이다(낱말 묶음마다 한 행 안에 있으면 된다. 행들은 같은 표여야 한다):
  tools는 --tools에, allowed는 --allowedTools에 넣는다는 것 / 구현자와 검토자는 보조 AI라는 것.
- 문장: 문단을 줄바꿈과, 마침표·물음표·느낌표 뒤의 빈칸에서 끊은 것이다(`checks.json`의 점처럼 뒤에 빈칸이 없으면 끊지 않는다).
  "한 문장, 이 순서"라고 적힌 낱말은 한 줄의 한 문장 안에 그 순서로 있어야 한다. 조건과 결과를 두 문장으로 나누면 통과하지 않는다.
- 띄우는 쪽의 규칙 여덟: 번호가 글자로 1부터 8까지 이어진 번호 목록 하나(같은 들여쓰기, 항목은 꼭 여덟)이고,
  규칙 N의 낱말은 N번 항목(그 아래 들여 쓴 줄 포함) 안에 있어야 한다. README, docs/hermes.md, docs/other-agents.md 셋 모두
  같은 낱말 표(RULES)로 본다. 0열 코드 울타리 속의 번호 목록은 보지 않는다.
- 뜻이 같은 꼴을 함께 받는 낱말(README는 높임말이다): "멈추"는 멈추/멈춘/멈춤/멈춥/멈춰, "묻는다"는 묻는다/묻습니다,
  "알린다"는 알린다/알리고/알립니다, "돌려 보지 않았다"는 돌려 보지 않았…/돌려 본 적이 없…, "이름만 같"은 이름만 같…/이름이 같…,
  "다른"은 다른/다릅…/다르…. "…않"으로 끝나는 낱말(띄우지 않, 찾지 않 등)은 않는다/않습니다/않고를 모두 받는다.

맨 아래 KeptAsIs 묶음만 지금 문서로도 통과한다(회귀 방지와, 명령을 옮겨 적을 때 지킬 것). 나머지는 문서가 고쳐져야 통과한다.
찾지 못하면 빈 값을 돌려주므로, 문서가 아직 없을 때도 가져오기 오류가 아니라 단언 실패로 끝난다.
실행: <python> -m pytest tests/test_skills_handoff.py -rA
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))

FENCE = "```"
LIST_ITEM = re.compile(r"^([-*+]|\d+[.)])\s")
ORDERED = re.compile(r"^(\s*)(\d+)[.)]\s")
# 문장이 끝나는 곳: 줄바꿈, 또는 마침표·물음표·느낌표(뒤에 닫는 따옴표·괄호·강조 글자가 붙을 수 있다) 뒤의 빈칸
SENTENCE_END = re.compile(r"\n|(?<=[.?!])[)\"'`*_”’]*\s+")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def w(word):
    """영문 낱말 하나. 한글 조사가 바로 붙어도 맞도록(예: needs가) 영문자 경계만 본다."""
    return r"(?<![A-Za-z_])" + re.escape(word) + r"(?![A-Za-z_])"


def bare(word):
    """옵션(--tools, --aux)이나 더 긴 이름(allowedTools, allowed_files)의 일부가 아닌 낱말 하나."""
    return r"(?<![-A-Za-z_])" + re.escape(word) + r"(?![A-Za-z_])"


def kw(label, pat=None):
    """핵심 낱말 (보여 줄 이름, 정규식). 정규식을 주지 않으면 글자 그대로이되 빈칸은 있어도 없어도 된다."""
    if pat is None:
        pat = r"\s*".join(re.escape(part) for part in label.split(" "))
    return (label, pat)


def seq(label, *parts):
    """한 문장 안에 parts(정규식들)가 이 순서로 있어야 하는 핵심 낱말. 조건과 결과가 한 문장에 있는지 볼 때 쓴다."""
    return (label, tuple(parts))


# 뜻이 같은 꼴을 함께 받는 낱말
STOP_RE = r"멈(추|춘|춤|춥|춰)"
ASK_RE = r"묻는다|묻습니다"
STOP = kw("멈추(멈춘다, 멈춤)", STOP_RE)
ASK = kw("묻는다", ASK_RE)
TELL = kw("알린다(알리고, 알립니다)", r"알린다|알리고|알립니다")
NOT_RUN = kw("돌려 보지 않았다(돌려 본 적이 없다)", r"돌려\s*보지\s*않았|돌려\s*본\s*적이\s*없")
NEEDS = kw("needs", w("needs"))
UNRENDERED = kw("unrendered", w("unrendered"))
EXTRA = kw("extra", w("extra"))
PLACE = kw("값의 자리(또는 자리 글자, <작업 브랜치> 같은 것)",
           r"값의\s*자리|자리\s*글자|<작업 브랜치>|<시작 커밋>|<평가 대상 커밋>|<마지막 평가의 대상 커밋>")
DIRECT = r"Hermes가\s*직접\s*지휘"


def indent(line):
    return len(line) - len(line.lstrip(" \t"))


def headings(text):
    """[(줄 번호, 수준, 제목)]. 코드 울타리 안의 줄은 제목으로 치지 않는다."""
    out, fenced = [], False
    for i, line in enumerate(text.splitlines()):
        if line.lstrip().startswith(FENCE):
            fenced = not fenced
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m and not fenced:
            out.append((i, len(m.group(1)), m.group(2).strip()))
    return out


def sections(text, title_re):
    """제목이 title_re에 맞는 절들. 절은 제목 줄부터, 같거나 더 높은 수준의 다음 제목 앞까지다."""
    lines, heads, found = text.splitlines(), headings(text), []
    for idx, (start, level, title) in enumerate(heads):
        if not re.search(title_re, title):
            continue
        end = len(lines)
        for nxt, nxt_level, _ in heads[idx + 1:]:
            if nxt_level <= level:
                end = nxt
                break
        found.append("\n".join(lines[start:end]))
    return found


def section(text, title_re):
    """제목이 title_re에 맞는 첫 절. 없으면 ''."""
    found = sections(text, title_re)
    return found[0] if found else ""


def chunks(text):
    """토막들: 제목 줄부터 바로 다음 제목(수준을 가리지 않는다) 앞까지. 첫 제목 앞의 글도 토막 하나다."""
    lines = text.splitlines()
    cuts = [0] + [start for start, _, _ in headings(text)] + [len(lines)]
    return ["\n".join(lines[a:b]) for a, b in zip(cuts, cuts[1:]) if b > a]


def head_part(text):
    """문서의 머리 부분: 첫 제목(#)부터 첫 '## ' 수준 제목 앞까지."""
    lines = text.splitlines()
    for start, level, _ in headings(text):
        if level >= 2:
            return "\n".join(lines[:start])
    return text


def units(text):
    """문단들(이 파일 맨 위 설명의 넷). 낱말이 함께 있는지는 이 덩어리 하나 안에서 본다."""
    out, state = [], {"cur": [], "kind": None}  # kind: None | "para" | "item"

    def close():
        cur = state["cur"]
        while cur and not cur[-1].strip():
            cur.pop()
        if cur:
            out.append("\n".join(cur))
        state["cur"], state["kind"] = [], None

    lines, i = text.splitlines(), 0
    while i < len(lines):
        line = lines[i]
        if line.startswith(FENCE):  # 0열 울타리
            close()
            j = i + 1
            while j < len(lines) and not lines[j].startswith(FENCE):
                j += 1
            if line[len(FENCE):].strip().lower() in ("markdown", "md"):
                out.extend(units("\n".join(lines[i + 1:j])))
            else:
                out.append("\n".join(lines[i:j + 1]))
            i = j + 1
            continue
        if re.match(r"^#{1,6}\s", line):  # 제목 줄은 문단에 들지 않는다
            close()
        elif line.startswith("|"):  # 0열 표의 행 하나가 문단 하나다
            close()
            out.append(line)
        elif not line.strip():
            if state["kind"] == "item":
                state["cur"].append(line)  # 뒤에 들여 쓴 줄이 오면 같은 항목이다
            else:
                close()
        elif line[0] in " \t":
            if state["kind"] is None:
                state["kind"] = "para"
            state["cur"].append(line)
        elif LIST_ITEM.match(line):
            if state["kind"] == "para":
                state["cur"].append(line)  # 문단에 빈 줄 없이 붙은 목록
            else:
                close()
                state["kind"], state["cur"] = "item", [line]
        else:
            if state["kind"] == "item":
                close()
            if state["kind"] is None:
                state["kind"] = "para"
            state["cur"].append(line)
        i += 1
    close()
    return out


def tables(text):
    """0열에서 시작하는 표들. 표 하나는 '|'로 시작하는 줄이 이어진 것이고, 행(줄)들의 목록이다. 울타리 속은 보지 않는다."""
    out, cur, fenced = [], [], False
    for line in text.splitlines():
        if line.startswith(FENCE):
            fenced = not fenced
        if not fenced and line.startswith("|"):
            cur.append(line)
            continue
        if cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def ordered_lists(text):
    """번호 목록들 [[(번호, 항목 전체), ...], ...]. 한 목록은 같은 들여쓰기의 번호 항목이 이어진 것이고,
    항목은 그 아래 더 들여 쓴 줄(빈 줄 포함)까지다. 0열 코드 울타리는 목록을 끊고, 그 속은 보지 않는다."""
    done, opened, fenced = [], {}, False

    def close(pred):
        for key in [k for k in opened if pred(k)]:
            done.append(opened.pop(key))

    for line in text.splitlines():
        if line.startswith(FENCE):
            fenced = not fenced
            close(lambda k: True)
            continue
        if fenced:
            continue
        if not line.strip():
            for lst in opened.values():
                lst[-1][1].append(line)
            continue
        n, m = indent(line), ORDERED.match(line)
        close(lambda k: k > n or (k == n and not m))
        for key, lst in opened.items():
            if key < n:
                lst[-1][1].append(line)
        if m:
            opened.setdefault(n, []).append((int(m.group(2)), [line]))
    close(lambda k: True)
    return [[(num, "\n".join(body)) for num, body in lst] for lst in done]


def fences(text):
    """코드 울타리의 속들(들여 쓴 울타리 포함)."""
    out, cur = [], None
    for line in text.splitlines():
        if line.lstrip().startswith(FENCE):
            if cur is None:
                cur = []
            else:
                out.append("\n".join(cur))
                cur = None
        elif cur is not None:
            cur.append(line)
    return out


def sentences(text):
    """문장들. 줄바꿈과, 마침표·물음표·느낌표 뒤의 빈칸에서 끊는다(파일 이름 속의 점에서는 끊지 않는다)."""
    return [s for s in SENTENCE_END.split(text) if s.strip()]


def in_order(sentence, parts):
    """parts가 sentence 안에 이 순서로(겹치지 않게) 있는가."""
    pos = 0
    for part in parts:
        m = re.compile(part).search(sentence, pos)
        if not m:
            return False
        pos = m.end()
    return True


def has(text, pat):
    """핵심 낱말 하나가 text에 있는가. pat이 seq()의 묶음이면 한 문장 안에 그 순서로 있어야 한다."""
    if isinstance(pat, tuple):
        return any(in_order(s, pat) for s in sentences(text))
    return re.search(pat, text) is not None


def lacking(text, keys):
    """keys 가운데 text에 없는 낱말의 이름들."""
    return [label for label, pat in keys if not has(text, pat)]


def closest(blocks, keys):
    """keys를 가장 많이 담은 덩어리에서도 빠진 낱말의 이름들. 모두 담은 덩어리가 있으면 []."""
    best = [label for label, _ in keys]
    for block in blocks:
        miss = lacking(block, keys)
        if len(miss) < len(best):
            best = miss
    return best


def spread_missing(text, groups, near=()):
    """groups(낱말 묶음들)가 한 덩이에 있지 않을 때, 가장 가까운 덩이에서도 빠진 낱말의 이름들. 있으면 [].
    한 덩이는 둘 가운데 하나다.
    - 문단 하나: near와 모든 묶음의 낱말이 그 문단 안에 있다.
    - 표 하나: 묶음마다 그 표의 한 행 안에 낱말이 함께 있고, near는 그 표가 든 토막 안에 있다."""
    best = closest(units(text), list(near) + [key for group in groups for key in group])
    for chunk in chunks(text):
        for rows in tables(chunk):
            miss = lacking(chunk, near)
            for group in groups:
                miss = miss + closest(rows, group)
            if len(miss) < len(best):
                best = miss
    return list(dict.fromkeys(best))


def lines_matching(text, *patterns):
    """모든 정규식이 같은 줄 안에서 맞는 줄들."""
    return [line for line in text.splitlines() if all(re.search(p, line) for p in patterns)]


class _Doc:
    """문서 하나를 읽는 바탕. unittest.TestCase와 함께 물려받아 쓴다(바탕 클래스만으로는 테스트가 모이지 않게)."""
    PATH = None

    def setUp(self):
        self.text = read(self.PATH)

    def assert_together(self, blocks, keys, what):
        """keys가 모두 한 문단 안에 함께 있어야 한다."""
        miss = closest(blocks, keys)
        self.assertFalse(miss, "%s: %s. 한 문단(0열 목록 항목 하나, 표의 행 하나) 안에 함께 있어야 하는 낱말 가운데, "
                               "가장 가까운 문단에도 없는 것: %s" % (self.PATH, what, miss))

    def assert_spread(self, text, groups, what, near=()):
        """groups가 한 문단 안에 모두 있거나, 같은 표의 행들에 묶음마다 있어야 한다(spread_missing)."""
        miss = spread_missing(text, groups, near)
        self.assertFalse(miss, "%s: %s. 한 문단 안에 모두 있거나 같은 표의 행들에 묶음마다 있어야 하는 낱말 가운데, "
                               "가장 가까운 곳에도 없는 것: %s" % (self.PATH, what, miss))


# --- 가. 네 단계 문서: 권한이 모자라 거부됐을 때 ---

DENIED = [kw("권한"), kw("거부"), STOP, TELL, NEEDS, kw("되풀이하지 않"), kw("돌아가는 길"), kw("찾지 않"), kw("막힌 곳")]


class _StageDenied(_Doc):
    def test_denied_rule_in_one_block(self):
        # C7: 받은 권한이 모자라 거부되면(조건) 그 자리에서 멈추고 needs의 항목으로 알린다, 같은 호출을 되풀이하지 않는다,
        # 돌아가는 길을 찾지 않는다, "막힌 곳"에 적는다(결과). 조건과 결과가 한 문단에 있어야 한다.
        # 표로 적으면 한 행 안에 다 있어야 한다(표 전체가 한 문단이 아니다).
        self.assert_together(units(self.text), DENIED, "권한이 모자라 거부됐을 때의 규칙이 없음")


class PlanDenied(_StageDenied, unittest.TestCase):
    PATH = "skills/plan/SKILL.md"


class DevDenied(_StageDenied, unittest.TestCase):
    PATH = "skills/dev/SKILL.md"


class EvalDenied(_StageDenied, unittest.TestCase):
    PATH = "skills/eval/SKILL.md"


class ReviewDenied(_StageDenied, unittest.TestCase):
    PATH = "skills/review/SKILL.md"


# --- 나. 개발 문서: needs 부르는 법, 구현자에게 주는 테스트 명령 ---

class DevNeeds(_Doc, unittest.TestCase):
    PATH = "skills/dev/SKILL.md"

    def test_needs_command_in_call_section(self):
        # C7: "프로그램 부르는 법" 절 안의 한 줄에 needs --work … --stage … [--task …]
        calls = section(self.text, r"프로그램\s*부르는\s*법")
        hits = lines_matching(calls, w("needs") + r"\s+--work", r"--stage", r"--task")
        self.assertTrue(hits, "개발 문서의 '프로그램 부르는 법' 절에 needs --work … --stage … --task 꼴의 줄이 없음")

    def test_implementer_test_command_is_needs_output(self):
        # C7: 구현자에게 주는 테스트 명령은 needs가 낸 그 할 일의 테스트 명령과 같은 것이다
        keys = [kw("구현자"), kw("테스트 명령"), NEEDS, kw("같은(같다)", r"같(은|다|습니다|아야)")]
        self.assert_together(units(self.text), keys, "구현자에게 주는 테스트 명령이 needs가 낸 것과 같다는 문장이 없음")


# --- 다. README ---

class ReadmeHandoff(_Doc, unittest.TestCase):
    PATH = "README.md"

    def test_needs_paragraph_stops_on_missing_and_extra(self):
        # C7: needs 한 단락. --granted 대조는 빠진 것이 있어도, 필요 이상으로 준 것이 있어도 멈춘다
        keys = [NEEDS, kw("--format claude"), kw("--granted"), kw("빠진"), kw("필요 이상"), STOP]
        self.assert_together(units(self.text), keys, "needs와 --granted 대조를 설명하는 단락이 없음")

    def test_contract_aux_example_in_code_block(self):
        # C7: 검사 계약의 aux 예(명령마다 문자열 목록)가 코드 블록 안에 있다
        hits = [f for f in fences(self.text) if re.search(r'"aux"\s*:\s*\[\s*\[\s*"', f)]
        self.assertTrue(hits, 'README의 코드 블록에 검사 계약의 "aux": [["…", …], …] 예가 없음')

    def test_contract_aux_is_not_preflight_aux(self):
        # C7: 검사 계약의 aux와 preflight의 --aux <경로>는 이름만 같고 다른 것이다
        keys = [kw("--aux"), kw("aux", bare("aux")), kw("검사 계약"),
                kw("이름만 같(이름이 같)", r"이름만\s*같|이름이\s*같"), kw("다른(다르다, 다릅니다)", r"다른|다릅|다르")]
        self.assert_together(units(self.text), keys, "검사 계약의 aux와 preflight의 --aux가 이름만 같고 다른 것이라는 줄이 없음")

    def test_policy_line_and_aux_mismatch_stops_and_asks(self):
        # C7: 운용 정책의 "부가 검사" 줄과 프로그램이 읽는 aux가 어긋나면 멈추고 사람에게 묻는다.
        # 지금 README에는 "부가 검사", "멈추고", "묻습니다"가 든 항목이 이미 있다(운용 정책 칸의 "hb 규칙과 부딪치면").
        # 그래서 조건(어긋나면)과 결과(멈추고, 묻는다)를 한 문장 안에서 순서대로 보고, 그 문장이 aux가 든 문단에 있어야 한다.
        keys = [kw("부가 검사"), kw("aux", bare("aux")),
                seq("어긋… 멈추… 묻는다(한 문장, 이 순서)", r"어긋", STOP_RE, ASK_RE)]
        self.assert_together(units(self.text), keys, "'부가 검사' 줄과 aux가 어긋나면 멈추고 묻는다는 문장이 없음")

    def test_file_list_has_new_tests(self):
        # C7: "들어 있는 것" 절의 목록에 이번 작업의 테스트 파일 넷(이름과 설명)
        listing = section(self.text, r"들어\s*있는\s*것")
        names = ("test_hb_needs.py", "test_hb_needs_dev.py", "test_hb_needs_claude.py", "test_skills_handoff.py")
        missing = [n for n in names if not lines_matching(listing, r"^\s*(tests/)?" + re.escape(n) + r"\s+\S")]
        self.assertFalse(missing, "README '들어 있는 것' 목록에 없는 테스트 파일(이름 뒤에 설명): %s" % missing)


# --- 라. README와 실행기 문서 둘: 띄우는 쪽의 규칙 여덟 ---
# 세 문서가 같은 낱말 표를 쓴다. README는 높임말이라 끝말은 두 말씨를 모두 받는다(띄우지 않는다/않습니다 등).

RULES = [
    ("ok일 때만 띄운다. 빠진 것이 있어도 필요 이상으로 준 것이 있어도 띄우지 않는다",
     [NEEDS, kw("--granted"), kw("ok", w("ok")),
      seq("빠진… 필요 이상… 띄우지 않…(한 문장, 이 순서)", r"빠진", r"필요\s*이상", r"띄우지\s*않")]),
    ("권한 단위는 단계별·할 일별, 다음 할 일은 다시 계산", [kw("단계별"), kw("할 일별"), kw("다시 계산")]),
    ("승인은 사람의 원문만, 다시 전달한 글은 새 승인이 아니다", [kw("사람의 원문"), kw("새 승인이 아")]),
    ("범위 안에서는 \"계속\"을 다시 받지 않는다. 범위 밖이거나 hb가 물으라고 정한 경우에만 묻는다",
     [kw("범위 안"), kw("계속"), kw("다시 받지 않"),
      seq("범위 밖… 묻는다(한 문장, 이 순서)", r"범위\s*밖", ASK_RE)]),
    ("사람의 원문과 옮겨 적은 말을 구분", [kw("원문"), kw("옮겨 적은 말"), kw("구분")]),
    ("거부된 호출을 같은 방식으로 다시 보내지 않는다, 무엇을 바꿨는지 적는다",
     [kw("거부된 호출"), kw("같은 방식"), kw("다시 보내지 않"), kw("무엇을 바꿨는지")]),
    ("모의 명령이 됐다고 실명령의 권한이 확인된 것으로 보지 않는다", [kw("모의 명령"), kw("실명령"), kw("보지 않")]),
    ("Bash(...) 규칙의 인자에 닫는 괄호를 넣지 않는다", [kw("Bash("), kw("닫는 괄호"), kw("넣지 않")]),
]


class _LauncherRules(_Doc):
    def setUp(self):
        super().setUp()
        # 번호가 글자로 1..8인 번호 목록들 가운데 규칙을 가장 많이 담은 것
        self.lists = [lst for lst in ordered_lists(self.text) if [num for num, _ in lst] == list(range(1, 9))]
        self.best = max(self.lists, key=self._score) if self.lists else None

    @staticmethod
    def _score(lst):
        return sum(1 for (_, body), (_, keys) in zip(lst, RULES) if not lacking(body, keys))

    def _rule(self, no):
        self.assertTrue(self.lists, "%s: 번호가 1부터 8까지 이어진 번호 목록(항목 여덟)이 없음" % self.PATH)
        name, keys = RULES[no - 1]
        miss = lacking(self.best[no - 1][1], keys)
        self.assertFalse(miss, "%s: 규칙 목록의 %d번 항목(%s)에 없는 낱말: %s" % (self.PATH, no, name, miss))

    def test_rules_are_one_numbered_list_of_eight(self):
        # C7: 규칙 여덟이 번호 목록 하나(1~8)로 묶여 있고, 여덟이 모두 그 한 목록에 차례대로 있다
        self.assertTrue(self.lists, "%s: 번호가 1부터 8까지 이어진 번호 목록(항목 여덟)이 없음" % self.PATH)
        missing = [no for no, ((_, body), (_, keys)) in enumerate(zip(self.best, RULES), 1) if lacking(body, keys)]
        self.assertFalse(missing, "%s: 여덟 규칙이 한 번호 목록에 차례대로 있지 않음. 제 번호에 없는 규칙: %s"
                         % (self.PATH, missing))

    def test_rule_1_launch_only_when_ok(self):
        # 전달 규칙 1: 빠진 것과 필요 이상으로 준 것 둘 다 띄우지 않는 조건으로 한 문장에
        # ("빠진 것이 있으면 띄우지 않는다. 필요 이상은 괜찮다"는 통과하지 않는다)
        self._rule(1)

    def test_rule_2_unit_and_recompute(self):
        self._rule(2)

    def test_rule_3_approval_is_original_text(self):
        self._rule(3)

    def test_rule_4_no_repeated_continue_within_scope(self):
        # 전달 규칙 4: 앞 절(범위 안에서는 다시 받지 않는다)과 뒤 절(범위 밖이면 묻는다)이 같은 항목에
        self._rule(4)

    def test_rule_5_original_and_paraphrase_apart(self):
        self._rule(5)

    def test_rule_6_no_same_retry_of_denied_call(self):
        self._rule(6)

    def test_rule_7_mock_command_is_not_real_command(self):
        self._rule(7)

    def test_rule_8_no_closing_paren_in_bash_rule(self):
        self._rule(8)


class ReadmeLauncherRules(_LauncherRules, unittest.TestCase):
    # C7: "README와 실행기 문서에 띄우는 쪽의 규칙이 있다". README에도 규칙 여덟을 번호 목록 하나(1~8)로 둔다
    PATH = "README.md"


class HermesLauncherRules(_LauncherRules, unittest.TestCase):
    PATH = "docs/hermes.md"


class OtherAgentsLauncherRules(_LauncherRules, unittest.TestCase):
    PATH = "docs/other-agents.md"


# --- 마. docs/hermes.md ---

class _Hermes(_Doc):
    PATH = "docs/hermes.md"

    def setUp(self):
        super().setUp()
        self.direct = "\n\n".join(sections(self.text, DIRECT))  # "Hermes가 직접 지휘할 때" 절(들)
        self.limits = "\n\n".join(sections(self.text, r"알려진\s*한계"))  # "알려진 한계" 절(들)
        # "한눈에" 절에서 그 아래에 든 "Hermes가 직접 지휘할 때" 절은 뺀다(옛 표의 글자로 통과하지 않게)
        glance = section(self.text, r"한눈에")
        for nested in sections(glance, DIRECT):
            glance = glance.replace(nested, "")
        self.glance = glance


class HermesGlance(_Hermes, unittest.TestCase):
    def test_launch_options_in_glance(self):
        # C7: "한눈에" 절 안에 Claude Code를 실행 옵션으로 띄우는 방식
        keys = [kw("--permission-mode dontAsk", r"--permission-mode\s+dontAsk"), kw("--tools", r"--tools(?![A-Za-z])"),
                kw("--allowedTools"), kw("--plugin-dir"), kw("/hb:")]
        miss = lacking(self.glance, keys)
        self.assertFalse(miss, "docs/hermes.md '한눈에' 절에 없는 것: %s" % miss)

    def test_launcher_is_hermes(self):
        # C7 역할 구분: 띄우는 쪽은 Hermes. 낱말 둘이 가까이 있는 것이 아니라 문장 꼴로 본다
        # ("띄우는 쪽은 Hermes…" 또는 "Hermes는 … 띄우는 쪽…"이 한 문장에)
        found = (re.search(r"띄우는\s*쪽(은|이)\s*Hermes", self.glance)
                 or has(self.glance, (r"Hermes(는|가)", r"띄우는\s*쪽")))
        self.assertTrue(found, "docs/hermes.md '한눈에' 절에 '띄우는 쪽은 Hermes'(또는 'Hermes는 띄우는 쪽') 꼴의 문장이 없음")

    def test_conductor_is_claude_code_session(self):
        # C7 역할 구분: 지휘는 띄워진 Claude Code 세션. "직접 지휘"라는 낱말로 채워지지 않게 "지휘는(가) … Claude Code 세션" 꼴로 본다
        found = has(self.glance, (r"지휘(는|가)", r"Claude\s*Code\s*세션"))
        self.assertTrue(found, "docs/hermes.md '한눈에' 절에 '지휘는 … Claude Code 세션' 꼴의 문장이 없음")

    def test_implementer_and_reviewer_are_sub_agents(self):
        # C7 역할 구분: 구현자와 검토자는 그 세션이 부르는 보조 AI.
        # 한 문단에 셋이 함께 있거나, 같은 표에서 구현자의 행과 검토자의 행에 각각 "보조 AI"가 있다
        sub = kw("보조 AI")
        self.assert_spread(self.glance, [[kw("구현자"), sub], [kw("검토자"), sub]],
                           "'한눈에' 절에 '구현자와 검토자는 보조 AI'가 없음")

    def test_command_uses_placeholder_for_session(self):
        # C7: 실행 명령의 꼴에서 사용자 환경에만 있는 이름(세션 번호)은 < >로 바꿔 적는다
        self.assertRegex(self.glance, r"--resume\s+<[^>\n]+>",
                         "docs/hermes.md '한눈에' 절에 --resume <…> 꼴의 실행 명령이 없음")


class HermesNeedsMapping(_Hermes, unittest.TestCase):
    def test_tools_and_allowed_go_to_options(self):
        # C7: needs --format claude의 tools는 --tools에, allowed는 --allowedTools에 넣는다.
        # 한 문단에 다섯이 함께 있거나, 같은 표에서 tools의 행에 --tools가, allowed의 행에 --allowedTools가 있고
        # 그 표가 든 토막(제목과 다음 제목 사이)에 --format claude가 있다
        groups = [[kw("tools", bare("tools")), kw("--tools", r"--tools(?![A-Za-z])")],
                  [kw("allowed", bare("allowed")), kw("--allowedTools")]]
        self.assert_spread(self.text, groups, "tools와 allowed를 어느 옵션에 넣는지가 없음", near=[kw("--format claude")])

    def test_unrendered_added_by_hand_stops_as_extra(self):
        # C7: unrendered 항목을 손으로 적어 더하면 extra로 멈춘다
        self.assert_together(units(self.text), [UNRENDERED, EXTRA, STOP],
                             "unrendered 항목을 손으로 더하면 extra로 멈춘다는 문장이 없음")

    def test_pipe_is_one_rule_per_subcommand(self):
        # 확인된 표기(진행표 "03 시작하기 전에"): 파이프가 든 명령은 부분 명령마다 규칙 하나
        self.assert_together(units(self.text), [kw("파이프"), kw("부분 명령")],
                             "파이프가 든 명령은 부분 명령마다 규칙 하나라는 문장이 없음")

    def test_redirection_is_bash_rule_and_edit_rule(self):
        # 확인된 표기: 리디렉션이 든 명령은 Bash(...) 하나와 대상의 Edit(...) 하나
        self.assert_together(units(self.text), [kw("리디렉션"), kw("Bash("), kw("Edit(")],
                             "리디렉션이 든 명령은 Bash(...)와 대상의 Edit(...) 둘이라는 문장이 없음")

    def test_glob_write_is_edit_rule(self):
        # 확인된 표기: 글롭이 든 쓰기는 Edit(...) 규칙
        self.assert_together(units(self.text), [kw("글롭"), kw("Edit(")],
                             "글롭이 든 쓰기는 Edit(...) 규칙이라는 문장이 없음")

    def test_placeholder_commands_stay_unrendered(self):
        # 진행표 "03"을 repair-preflight가 고쳤다: 값의 자리가 든 명령은 값을 주지 않으면 unrendered로 남는다.
        # 주는 법(--branch, --commit-message)이 같은 문단에 있어야 한다
        keys = [PLACE, UNRENDERED, seq("주지 않으면 … 남…(한 문장, 이 순서)", r"주지\s*않으면", r"남"),
                kw("--branch"), kw("--commit-message")]
        self.assert_together(units(self.text), keys,
                             "값의 자리가 든 명령은 값을 주지 않으면 unrendered로 남고, --branch와 --commit-message로 "
                             "준다는 문장이 없음")


class HermesHandoffNotes(_Hermes, unittest.TestCase):
    """진행표가 "04의 문서에 적는다"고 한 것. 띄우는 쪽이 모르면 대조에서 멈추거나 대조를 지나고도 거부되는 것들이다."""

    def test_read_skill_agent_rules_in_granted_are_extra(self):
        # 진행표 "03 시작하기 전에": 읽기 규칙(Read, Glob, Grep)과 Skill(...), Agent(...)는 allowed에 없으므로
        # --granted에 넣으면 extra다
        keys = [kw("Read", w("Read")), kw("Skill("), kw("Agent("), EXTRA]
        self.assert_together(units(self.text), keys,
                             "읽기 규칙과 Skill(...)·Agent(...) 규칙을 --granted에 넣으면 extra라는 문장이 없음")

    def test_needs_runs_on_dev_python_and_session_calls_verbatim(self):
        # 진행표 "막힌 곳": needs는 개발 때 쓸 파이썬으로 부르고, 세션은 needs가 낸 글자 그대로 부른다
        self.assert_together(units(self.text), [kw("파이썬"), NEEDS, kw("글자 그대로")],
                             "needs는 개발 때 쓸 파이썬으로 부르고 세션은 needs가 낸 글자 그대로 부른다는 문장이 없음")

    def test_commit_message_starting_with_dash_uses_equals_form(self):
        # 진행표 "02": '-'로 시작하는 커밋 메시지는 --commit-message=<글> 꼴로 준다
        self.assert_together(units(self.text), [kw("--commit-message=")],
                             "'-'로 시작하는 커밋 메시지는 --commit-message=<글> 꼴로 준다는 문장이 없음")

    def test_bracket_path_may_be_denied_even_when_ok(self):
        # 진행표 "03": 글자 그대로의 대괄호가 든 경로는 대조가 ok여도 실제 쓰기는 거부될 수 있다
        self.assert_together(units(self.text), [kw("대괄호"), kw("거부")],
                             "대괄호가 든 경로는 대조가 ok여도 실제 쓰기가 거부될 수 있다는 문장이 없음")

    def test_known_limit_placeholder_commands_are_decided_by_person(self):
        # 진행표 "03"을 repair-preflight가 고쳤다: 값의 자리가 든 명령(계획의 브랜치, 계획·평가·검수 단계의 커밋)은
        # 값을 주지 않으면 unrendered로 남고, --branch와 --commit-message로 주면 규칙으로 나온다. 남은 항목은 지금처럼
        # 사람이 정한다. "알려진 한계" 절 안의 한 문단(항목)에 있어야 한다
        keys = [UNRENDERED, PLACE, seq("주지 않으면 … 남…(한 문장, 이 순서)", r"주지\s*않으면", r"남"),
                kw("--branch"), kw("--commit-message"), kw("사람")]
        self.assert_together(units(self.limits), keys,
                             "'알려진 한계' 절에 값의 자리가 든 명령은 값을 주지 않으면 unrendered로 남고(--branch, "
                             "--commit-message로 준다) 사람이 정한다는 한계가 없음")


# 지금 문서의 두 표를 알아보는 글자 (표는 자리만 옮기고 그대로 둔다)
CHAT_TABLE = [kw("표 머리 '단계 | 여는 창'", r"(?m)^\|\s*단계\s*\|\s*여는\s*창\s*\|"),
              kw("계획 행의 hermes chat", r"(?m)^\|\s*계획\s*\|\s*`hermes chat`"),
              kw("평가 행의 hermes chat --ignore-rules", r"(?m)^\|\s*평가\s*\|[^|\n]*`hermes chat --ignore-rules`"),
              kw("검수 행의 hermes chat --ignore-rules", r"(?m)^\|\s*검수\s*\|[^|\n]*`hermes chat --ignore-rules`")]
REPLACE_TABLE = [kw("표 머리 '문서에 적힌 것 | Hermes에서 하는 법'", r"(?m)^\|\s*문서에\s*적힌\s*것\s*\|\s*Hermes에서\s*하는\s*법\s*\|"),
                 kw("/hb:plan 행", r"(?m)^\|\s*`/hb:plan`"),
                 kw("delegate_task 행", r"(?m)^\|[^\n]*`delegate_task\("),
                 kw("session_search 행", r"(?m)^\|[^\n]*`session_search`")]


class HermesDirectMode(_Hermes, unittest.TestCase):
    def test_hermes_chat_table_in_direct_section(self):
        # C7: hermes chat 표는 지우지 않고 "Hermes가 직접 지휘할 때"라는 제목의 절 안에 둔다
        self.assertTrue(self.direct, "docs/hermes.md에 제목에 'Hermes가 직접 지휘할 때'가 든 절이 없음")
        miss = lacking(self.direct, CHAT_TABLE)
        self.assertFalse(miss, "'Hermes가 직접 지휘할 때' 절 안에 hermes chat 표가 없음: %s" % miss)

    def test_replace_table_in_direct_section(self):
        # C7: "이 문서를 읽는 Hermes에게"의 바꿔 읽기 표도 같은 절(또는 그 아래 절) 안에 둔다
        self.assertTrue(self.direct, "docs/hermes.md에 제목에 'Hermes가 직접 지휘할 때'가 든 절이 없음")
        miss = lacking(self.direct, REPLACE_TABLE)
        self.assertFalse(miss, "'Hermes가 직접 지휘할 때' 절 안에 바꿔 읽기 표가 없음: %s" % miss)

    def test_direct_section_says_not_run(self):
        # C7: 이 방식은 돌려 보지 않았다고 그 자리에 적는다
        self.assertTrue(self.direct, "docs/hermes.md에 제목에 'Hermes가 직접 지휘할 때'가 든 절이 없음")
        miss = lacking(self.direct, [NOT_RUN])
        self.assertFalse(miss, "'Hermes가 직접 지휘할 때' 절 안에 '돌려 보지 않았다'가 없음")


class HermesStatus(_Hermes, unittest.TestCase):
    def test_head_says_claude_code_mode_is_in_real_use(self):
        # C7: 맨 위 확인 상태 줄. Claude Code를 띄우는 방식은 실제로 쓰고 있다
        self.assert_together(units(head_part(self.text)), [kw("Claude Code"), kw("실제로"), kw("쓰고 있")],
                             "머리 부분에 'Claude Code를 띄우는 방식은 실제로 쓰고 있다'가 없음")

    def test_head_says_direct_mode_not_run(self):
        # C7: 맨 위 확인 상태 줄. Hermes가 직접 지휘하는 방식은 돌려 보지 않았다
        self.assert_together(units(head_part(self.text)), [kw("직접 지휘"), NOT_RUN],
                             "머리 부분에 '직접 지휘하는 방식은 돌려 보지 않았다'가 없음")

    def test_known_limit_resumed_session_write_denied(self):
        # C7: 알려진 한계에 "재개한 세션에서 쓰기가 거부된 일이 있었고 원인은 확인하지 못했다"
        self.assert_together(units(self.limits), [kw("재개한 세션"), kw("쓰기"), kw("거부"), kw("원인")],
                             "'알려진 한계' 절에 재개한 세션의 쓰기 거부(원인 모름)가 없음")

    def test_old_never_run_sentence_is_qualified(self):
        # C7: "Hermes에서 실제로 돌려 본 적이 없다"가 두 방식을 구분하지 않은 채 남아 있지 않다.
        # 그 문장이 남아 있으면 같은 문단에 '직접 지휘'가 함께 있어야 한다.
        old = [u for u in units(self.text) if re.search(r"Hermes에서\s*실제로\s*돌려\s*본\s*적이\s*없다", u)]
        bad = [u for u in old if not re.search(r"직접\s*지휘", u)]
        self.assertFalse(bad, "'Hermes에서 실제로 돌려 본 적이 없다'가 두 방식을 구분하지 않은 채 남아 있음: %s" % bad)
        # 그 문장을 지우기만 해서는 안 된다. "알려진 한계" 절의 한 문단(항목)에, 돌려 보지 않은 것은 직접 지휘하는 방식이라고 적혀 있다
        self.assert_together(units(self.limits), [kw("직접 지휘"), NOT_RUN],
                             "'알려진 한계' 절에 '직접 지휘하는 방식은 돌려 보지 않았다'가 없음(옛 문장을 지우기만 함)")


# --- 바. 지금 문서로도 통과하는 것 (회귀 방지와, 명령을 옮겨 적을 때 지킬 것) ---

class KeptAsIs(_Hermes, unittest.TestCase):
    """이 묶음의 테스트는 문서를 고치기 전에도 통과한다. 고친 뒤에도 그대로여야 하는 것만 본다."""

    def test_hermes_chat_table_kept(self):
        # 회귀 방지: hermes chat 표가 남아 있다
        miss = lacking(self.text, CHAT_TABLE)
        self.assertFalse(miss, "docs/hermes.md에서 hermes chat 표가 없어지거나 바뀜: %s" % miss)

    def test_replace_table_kept(self):
        # 회귀 방지: 바꿔 읽기 표가 남아 있다
        miss = lacking(self.text, REPLACE_TABLE)
        self.assertFalse(miss, "docs/hermes.md에서 바꿔 읽기 표가 없어지거나 바뀜: %s" % miss)

    def test_no_user_environment_names(self):
        # 실행 명령을 옮겨 적을 때 사용자 환경에만 있는 이름을 그대로 적지 않는다: 계정 이름, 세션 번호(UUID), 실제 경로
        # (명령이 < >로 바뀐 꼴로 적혀 있는지는 HermesGlance.test_command_uses_placeholder_for_session이 본다)
        self.assertNotRegex(self.text, r"(?<![A-Za-z0-9_])lds(?![A-Za-z0-9_])", "docs/hermes.md에 계정 이름이 그대로 있음")
        self.assertNotRegex(self.text, r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}",
                            "docs/hermes.md에 세션 번호(UUID)가 그대로 있음")
        self.assertNotRegex(self.text, r"/Users/", "docs/hermes.md에 사용자 환경의 실제 경로가 있음")


if __name__ == "__main__":
    unittest.main()
