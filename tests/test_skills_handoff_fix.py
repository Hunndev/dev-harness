"""개발을 처음 시작할 때의 순서(C4, C5)와 격리 시험의 실측 결과(C6)가 문서에 적혀 있는지 보는 문서 내용 테스트.

tests/test_skills_handoff.py처럼 문서의 문장을 읽는다. 낱말이 문서 어딘가에 한 번 나온 것만으로 통과하지 않게
범위를 먼저 좁히고(절, 번호 목록의 항목, 문단, 문장), 그 안에 핵심 낱말이 함께 있는지 본다.
문장 전체를 글자 그대로 고정하지 않는다. 도우미는 그 파일에서 옮겨 왔다(그 파일이 바뀌어도 이 파일이 깨지지 않게
가져다 쓰지 않는다).

범위를 가르는 법 (문서를 쓰는 쪽이 알아야 하는 것):

- 절: 제목 줄부터, 같거나 더 높은 수준의 다음 제목 앞까지다(아래 수준의 제목은 그 절에 든다).
  코드 울타리(```) 안의 '#' 줄은 제목으로 치지 않는다. 같은 이름의 절이 여럿이면("알려진 한계", "근거") 모두 합쳐 본다.
- 문단: 빈 줄로 가른 덩어리, 0열에서 시작하는 목록 항목 하나(그 아래 들여 쓴 줄 포함), 0열 표의 행 하나, 0열 코드 울타리 하나.
- 문장: 문단을 줄바꿈과, 마침표·물음표·느낌표 뒤의 빈칸에서 끊은 것이다(`state.json`의 점처럼 뒤에 빈칸이 없으면 끊지 않는다).
  "한 문장"이라고 적힌 낱말은 한 줄의 한 문장 안에 함께 있어야 한다. "이 순서"라고 적힌 것은 그 순서여야 한다.
- 띄우는 쪽의 규칙: 번호가 글자로 1부터 8까지 이어진 번호 목록(같은 들여쓰기, 항목은 꼭 여덟) 가운데
  1번 항목에 --granted가, 8번 항목에 Bash(가 든 것이다. 순서의 문장은 그 목록의 2번 항목(그 아래 들여 쓴 줄 포함) 안에 있어야 한다.
- README는 높임말이다. 끝말은 두 말씨를 모두 받는다(띄운다/띄웁니다, 않는다/않습니다, 알린다/알립니다 등).

지금 문서로도 통과하는 것은 셋뿐이다(회귀 방지): 세 문서의 규칙 목록이 1~8 하나인 것, 그 2번 항목의 기존 두 문장,
개발 문서 "시작할 때"의 1~4번. 나머지는 문서가 고쳐져야 통과한다.
찾지 못하면 빈 값을 돌려주므로, 문서가 아직 없을 때도 가져오기 오류가 아니라 단언 실패로 끝난다.
실행: <python> -m pytest tests/test_skills_handoff_fix.py -rA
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
    """영문 낱말 하나. 한글 조사가 바로 붙어도 맞도록(예: summary를) 영문자 경계만 본다."""
    return r"(?<![A-Za-z_])" + re.escape(word) + r"(?![A-Za-z_])"


def kw(label, pat=None):
    """핵심 낱말 (보여 줄 이름, 정규식). 정규식을 주지 않으면 글자 그대로이되 빈칸은 있어도 없어도 된다."""
    if pat is None:
        pat = r"\s*".join(re.escape(part) for part in label.split(" "))
    return (label, pat)


class _Seq(tuple):
    """한 문장 안에 이 순서로 있어야 하는 정규식들."""


class _Together(tuple):
    """한 문장 안에 (순서는 가리지 않고) 함께 있어야 하는 정규식들."""


def seq(label, *parts):
    """한 문장, 이 순서."""
    return (label, _Seq(parts))


def together(label, *parts):
    """한 문장, 순서는 가리지 않는다. 조건과 결과가 한 문장에 있는지 볼 때 쓴다."""
    return (label, _Together(parts))


# 뜻이 같은 꼴을 함께 받는 낱말 (README는 높임말)
STOP_RE = r"멈(추|춘|춤|춥|춰)"
TELL_RE = r"알(린|리고|립|려야|려\s*준)"
STOP = kw("멈추(멈춘다, 멈춥니다)", STOP_RE)
TELL = kw("알린다(알린 뒤, 알리고, 알립니다)", TELL_RE)
NEEDS = kw("needs", w("needs"))
SUMMARY = kw("summary", w("summary"))
PREFLIGHT = w("preflight")
BASELINE = w("baseline")
LAUNCH_RE = r"띄(운|웁|워|우|울)"
START_LIST_RE = r"시작할\s*때의\s*목록"
TASK_LIST_RE = r"할\s*일(의|별)?\s*목록"
NO_STATE_RE = r"state\.json`?\s*(이|가)\s*(아직\s*)?없(을|으면|는|습|다|고)"
LOWER_RE = r"아래\s*폴더|하위\s*폴더"
SAME_NAME_RE = r"같은\s*이름|이름이\s*같"
ALLOWED_DONE_RE = r"허용(했|됐|되었|한다|된다|합니|됩니|되고|하고)"
# 맨 위 파일의 예전 꼴: ./ 뒤에 슬래시가 없는 이름 하나(<이름>이나 README.md 같은 것). <저장소 기준 경로>처럼 빈칸이 든 자리는 아니다
OLD_ROOT_RULE_RE = r"Edit\(\./(<[^>/\s]+>|[^/)\s`<]+)\)"
NEW_ROOT_RULE_RE = r"Edit\(/(?!/)"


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


def units(text):
    """문단들. 낱말이 함께 있는지는 이 덩어리 하나 안에서 본다."""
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
    """핵심 낱말 하나가 text에 있는가. seq()면 한 문장 안에 그 순서로, together()면 한 문장 안에 함께 있어야 한다."""
    if isinstance(pat, _Seq):
        return any(in_order(s, pat) for s in sentences(text))
    if isinstance(pat, _Together):
        return any(all(re.search(p, s) for p in pat) for s in sentences(text))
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

    def assert_has(self, text, keys, what):
        """keys가 모두 text(항목 하나, 절 하나 등) 안에 있어야 한다."""
        miss = lacking(text, keys)
        self.assertFalse(miss, "%s: %s. 없는 낱말: %s" % (self.PATH, what, miss))


# --- 가. 띄우는 쪽의 규칙 2 (C4): README, docs/hermes.md, docs/other-agents.md ---

class _Rule2(_Doc):
    def setUp(self):
        super().setUp()
        # 번호가 글자로 1..8이고, 1번 항목에 --granted, 8번 항목에 Bash(가 든 목록이 띄우는 쪽의 규칙이다
        self.rule_lists = [lst for lst in ordered_lists(self.text)
                           if [num for num, _ in lst] == list(range(1, 9))
                           and re.search(r"--granted", lst[0][1]) and re.search(r"Bash\(", lst[7][1])]
        self.rule2 = self.rule_lists[0][1][1] if self.rule_lists else ""

    def _item2(self, keys, what):
        self.assertTrue(self.rule_lists, "%s: 띄우는 쪽의 규칙(번호 1~8, 1번에 --granted, 8번에 Bash()의 번호 목록이 없음"
                        % self.PATH)
        self.assert_has(self.rule2, keys, "규칙 목록의 2번 항목에 %s" % what)

    def test_c4_rules_still_one_numbered_list_of_eight(self):
        # C4 "규칙은 번호 목록 하나에 여덟 그대로다": 순서의 문장을 9번 항목이나 따로 된 목록으로 적지 않는다.
        # (지금 문서로도 통과한다. 회귀 방지)
        self.assertEqual(len(self.rule_lists), 1,
                         "%s: 띄우는 쪽의 규칙이 번호 1~8의 목록 하나가 아님(찾은 수: %d)" % (self.PATH, len(self.rule_lists)))

    def test_c4_rule2_keeps_unit_and_recompute(self):
        # C4: 2번 항목의 기존 두 문장은 그대로 둔다. 권한 단위(단계별·할 일별) 한 문장, 다음 할 일은 needs로 다시 계산 한 문장.
        # (지금 문서로도 통과한다. 회귀 방지)
        keys = [seq("권한 단위… 단계별… 할 일별(한 문장, 이 순서)", r"권한\s*단위", r"단계별", r"할\s*일별"),
                seq("다음 할 일… needs… 다시 계산(한 문장, 이 순서)", r"다음\s*할\s*일", w("needs"), r"다시\s*계산")]
        self._item2(keys, "기존 두 문장(권한 단위, 다시 계산)이 없음")

    def test_c4_rule2_first_time_starts_with_start_list(self):
        # C4: 개발을 처음 시작할 때(state.json이 없을 때)는 할 일별 목록보다 먼저 개발을 시작할 때의 목록
        # (--stage dev, --task 없이)으로 띄운다. 조건(처음, state.json이 없을 때)과 순서(시작할 때의 목록이 먼저)가 한 문장에 있다.
        keys = [together("처음… state.json이 없… 시작할 때의 목록… 먼저(한 문장)",
                         r"처음", NO_STATE_RE, START_LIST_RE, r"먼저"),
                kw("--stage dev", r"--stage\s+dev"),
                seq("--task … 없이(한 문장, 이 순서)", r"--task", r"없이")]
        self._item2(keys, "처음(state.json이 없을 때)에는 개발을 시작할 때의 목록(--task 없이)이 먼저라는 문장이 없음")

    def test_c4_rule2_task_list_after_baseline(self):
        # C4: 그 세션이 바탕 검사가 끝났다고 알린 뒤에 첫 할 일의 목록으로 띄운다
        keys = [seq("바탕 검사… 뒤… 할 일의 목록… 띄운다(한 문장, 이 순서)",
                    r"바탕\s*검사", r"뒤|다음|후", TASK_LIST_RE, LAUNCH_RE)]
        self._item2(keys, "바탕 검사가 끝난 뒤에 할 일의 목록으로 띄운다는 문장이 없음")

    def test_c4_rule2_two_lists_not_merged(self):
        # C4: 두 목록을 합쳐 주지 않는다
        keys = [seq("두 목록… 합쳐 주지 않…(한 문장, 이 순서)", r"두\s*목록", r"합쳐\s*주지\s*않")]
        self._item2(keys, "두 목록을 합쳐 주지 않는다는 문장이 없음")

    def test_c4_rule2_tells_which_list(self):
        # C4: 띄울 때 어느 목록으로 띄웠는지(시작할 때의 목록인지, 할 일 몇 번의 목록인지)를 전달한다
        keys = [together("어느 목록… 띄웠는지… 전달(한 문장)", r"어느\s*목록", r"띄웠는지", r"전달"),
                kw("시작할 때의 목록인지", START_LIST_RE + r"인지"),
                kw("할 일 몇 번의 목록인지", r"할\s*일\s*몇\s*번")]
        self._item2(keys, "어느 목록으로 띄웠는지 전달한다는 문장이 없음")


class ReadmeRule2(_Rule2, unittest.TestCase):
    PATH = "README.md"


class HermesRule2(_Rule2, unittest.TestCase):
    PATH = "docs/hermes.md"


class OtherAgentsRule2(_Rule2, unittest.TestCase):
    PATH = "docs/other-agents.md"


# --- 나. 개발 문서 "시작할 때" (C5) ---

# 지금의 1~4번 항목의 핵심 낱말 (약하게 하지 않는다)
START_STEPS = [
    ("작업 브랜치, 상태 '확정'이 아니면 멈춘다", [kw("작업 브랜치"), kw("INDEX.md"), kw("확정"), STOP]),
    ("state.json이 있으면 바탕 검사를 하지 않고 이어 간다",
     [kw("state.json"), kw("바탕 검사를 하지 않"), kw("완료가 아닌 첫 할 일", r"완료.{0,3}가\s*아닌\s*첫\s*할\s*일"),
      kw("두 번째 바탕 검사"), kw("거절")]),
    ("처음이면 preflight 뒤 baseline, stop이면 돌리지 않는다, 커밋되지 않은 변경",
     [kw("처음"), kw("baseline", BASELINE), kw("preflight", PREFLIGHT), kw("stop", w("stop")), kw("커밋되지 않은 변경")]),
    ("baseline이 ok면 summary를 INDEX.md에", [kw("baseline", BASELINE), kw("ok", w("ok")), SUMMARY, kw("INDEX.md"),
                                             kw("원래 깨져 있던 것")]),
]


class DevStart(_Doc, unittest.TestCase):
    PATH = "skills/dev/SKILL.md"

    def setUp(self):
        super().setUp()
        self.start = section(self.text, r"^시작할\s*때")  # "## 시작할 때" 절(아래 수준의 제목 포함)
        self.blocks = units(self.start)

    def _need_section(self):
        self.assertTrue(self.start, "skills/dev/SKILL.md에 제목이 '시작할 때'인 절이 없음")

    def test_c5_start_list_session_stops_after_baseline(self):
        # C5 (가): 개발을 시작할 때의 목록으로 띄워졌다고 전달받은 세션은 바탕 검사의 summary를 INDEX.md에 적고 알린 뒤 멈춘다.
        # 같은 세션에서 할 일로 넘어가지 않는다. 조건(한 문장)과 결과가 "시작할 때" 절의 한 문단(목록 항목 하나)에 있다
        self._need_section()
        keys = [together("시작할 때의 목록… 전달받(한 문장)", START_LIST_RE, r"전달받"),
                SUMMARY, kw("INDEX.md"), TELL, STOP,
                seq("같은 세션… 넘어가지 않…(한 문장, 이 순서)", r"같은\s*세션", r"넘어가지\s*않")]
        self.assert_together(self.blocks, keys,
                             "'시작할 때' 절에 시작할 때의 목록으로 띄워진 세션은 summary를 적고 알린 뒤 멈춘다는 문단이 없음")

    def test_c5_task_list_without_state_stops_before_preflight(self):
        # C5 (나): 할 일의 목록으로 띄워졌다고 전달받았는데 state.json이 없으면 preflight와 baseline을 부르지 않고 멈추고,
        # 개발을 시작할 때의 목록으로 먼저 띄워야 한다고 알린다. 조건과 결과가 한 문단에 있다
        self._need_section()
        keys = [together("할 일의 목록… 전달받… state.json이 없(한 문장)", TASK_LIST_RE, r"전달받", NO_STATE_RE),
                seq("preflight… baseline… 부르지 않…(한 문장, 이 순서)", PREFLIGHT, BASELINE, r"(부르지|돌리지)\s*않"),
                STOP, TELL, kw("시작할 때의 목록", START_LIST_RE)]
        self.assert_together(self.blocks, keys,
                             "'시작할 때' 절에 할 일의 목록인데 state.json이 없으면 preflight와 baseline을 부르지 않고 "
                             "멈추고 알린다는 문단이 없음")

    def test_c5_not_told_follows_document_order(self):
        # C5 (다): 어느 목록인지 전달받지 못한 세션(사람이 직접 연 창 포함)은 지금과 같이 문서 순서대로 한다
        self._need_section()
        keys = [together("어느 목록… 전달받지 못(한 문장)", r"어느\s*목록", r"전달(받지|되지)\s*(못|않)"),
                kw("문서 순서대로(지금과 같이, 1~4번대로)",
                   r"순서대로|지금(과|처럼)\s*같|1\s*[~-]\s*4\s*번")]
        self.assert_together(self.blocks, keys,
                             "'시작할 때' 절에 어느 목록인지 전달받지 못하면 지금과 같이 문서 순서대로 한다는 문단이 없음")

    def test_c5_start_steps_1_to_4_kept(self):
        # C5: 지금의 1~4번은 약하게 하지 않는다. "시작할 때" 절에 1부터 이어지는 번호 목록이 있고,
        # 1~4번 항목에 각 항목의 핵심 낱말이 그대로 있다(뒤에 항목을 더하는 것은 된다). (지금 문서로도 통과한다. 회귀 방지)
        self._need_section()
        lists = [lst for lst in ordered_lists(self.start) if [num for num, _ in lst][:4] == [1, 2, 3, 4]]
        self.assertTrue(lists, "skills/dev/SKILL.md '시작할 때' 절에 1~4로 이어지는 번호 목록이 없음")
        best, best_miss = None, None
        for lst in lists:
            miss = [(no, name, lacking(body, keys))
                    for no, ((_, body), (name, keys)) in enumerate(zip(lst, START_STEPS), 1) if lacking(body, keys)]
            if best_miss is None or len(miss) < len(best_miss):
                best, best_miss = lst, miss
        self.assertFalse(best_miss, "skills/dev/SKILL.md '시작할 때'의 1~4번 항목에서 빠진 낱말: %s" % best_miss)


# --- 다. docs/hermes.md의 실측 결과 (C6) ---

class HermesMeasured(_Doc, unittest.TestCase):
    PATH = "docs/hermes.md"

    def setUp(self):
        super().setUp()
        glance = section(self.text, r"한눈에")
        for nested in sections(glance, r"Hermes가\s*직접\s*지휘"):  # 그 아래에 든 "직접 지휘" 절은 뺀다
            glance = glance.replace(nested, "")
        self.glance = glance
        self.notation = section(self.text, r"확인된\s*표기")
        self.limits = "\n\n".join(sections(self.text, r"알려진\s*한계"))
        self.evidence = "\n\n".join(sections(self.text, r"^근거"))

    def test_c6_glance_first_time_launches_start_list_once_more(self):
        # C6(할 일 02 "한눈에"): "단계마다(개발은 할 일마다)"가 순서와 어긋나 보이지 않게,
        # 개발을 처음 시작할 때는 시작할 때의 목록으로 한 번 더 띄운다는 문장이 "한눈에" 절에 있다
        keys = [together("처음… 시작할 때의 목록… 한 번 더(또는 먼저)(한 문장)",
                         r"처음", START_LIST_RE, r"한\s*번\s*더|먼저")]
        self.assert_has(self.glance, keys, "'한눈에' 절에 처음에는 시작할 때의 목록으로 한 번 더 띄운다는 문장이 없음")

    def test_c6_notation_root_file_new_rule_and_lower_folder(self):
        # C6: "확인된 표기" 절의 한 항목에 맨 위 파일(슬래시가 없는 경로)의 새 표기 Edit(/…)와,
        # 아래 폴더의 같은 이름 파일은 거부된다(맞지 않는다)는 것과 근거(격리 시험)가 함께 있다
        self.assertTrue(self.notation, "docs/hermes.md에 '확인된 표기' 절이 없음")
        keys = [kw("Edit(/ (맨 위 파일의 새 표기)", NEW_ROOT_RULE_RE),
                kw("맨 위(또는 슬래시가 없는)", r"맨\s*위|슬래시가\s*없"),
                kw("아래 폴더", LOWER_RE), kw("같은 이름", SAME_NAME_RE),
                kw("거부(맞지 않)", r"거부|맞지\s*않|허용하지\s*않|허용되지\s*않"),
                kw("격리 시험")]
        self.assert_together(units(self.notation), keys,
                             "'확인된 표기' 절에 맨 위 파일의 새 표기(Edit(/…))와 아래 폴더의 같은 이름 파일 이야기가 함께 든 항목이 없음")

    def test_c6_notation_slash_path_stays_dot_form(self):
        # C6(할 일 02 "확인된 표기"): 슬래시가 든 경로는 Edit(./<경로>) 꼴 그대로다
        self.assertTrue(self.notation, "docs/hermes.md에 '확인된 표기' 절이 없음")
        keys = [kw("슬래시가 든(있는)", r"슬래시가\s*(든|있는|가운데)"), kw("Edit(./", r"Edit\(\./"),
                kw("그대로(바뀌지 않)", r"그대로|바뀌지\s*않")]
        self.assert_together(units(self.notation), keys, "'확인된 표기' 절에 슬래시가 든 경로는 ./ 꼴 그대로라는 항목이 없음")

    def test_c6_old_dot_rule_allowed_lower_folder_same_name(self):
        # C6: Edit(./<이름>) 꼴(슬래시가 없는 이름)이 아래 폴더의 같은 이름 파일도 허용했다는 실측이 한 문장에 있다.
        # 지금 "알려진 한계"의 "…허용하는지"(시험하지 못했다는 말)로는 통과하지 않는다
        keys = [together("Edit(./<이름>)… 아래 폴더… 같은 이름… 허용했다(한 문장)",
                         OLD_ROOT_RULE_RE, LOWER_RE, SAME_NAME_RE, ALLOWED_DONE_RE)]
        self.assert_together(units(self.text), keys,
                             "Edit(./<이름>)이 아래 폴더의 같은 이름 파일도 허용했다는 실측 문장이 없음")

    # test_c6_root_glob_only_star_rest_unrendered는 지웠다(execution-handoff-glob). 맨 위 글롭 `*`가 규칙이 된다는 문장은
    # 실측(Edit(/s*)가 sub/a.py 쓰기를 허용)과 달라 없어야 하는 문장이 됐다. 새 사실은 tests/test_skills_handoff_glob.py가 본다.

    def test_c6_space_path_rule_allowed(self):
        # C6: 빈칸이 든 경로의 규칙이 허용됐다(실측). "허용하는지"(시험하지 못했다)로는 통과하지 않는다
        keys = [together("빈칸… 규칙… 허용됐다(한 문장)", r"빈칸|공백", r"규칙|Edit\(", ALLOWED_DONE_RE)]
        self.assert_together(units(self.text), keys, "빈칸이 든 경로의 규칙이 허용됐다는 문장이 없음")

    def test_c6_no_untested_two_sentence(self):
        # C6: 이 둘을 "시험하지 못한 것"이라고 적은 문장이 없다.
        # (지금 문서에는 있어서 실패한다)
        old = [s for s in sentences(self.text) if re.search(r"시험하지\s*못한\s*것이\s*둘", s)]
        self.assertFalse(old, "docs/hermes.md에 '시험하지 못한 것이 둘' 문장이 남아 있음: %s" % old)
        bad = [s for s in sentences(self.text)
               if re.search(r"시험하지\s*못", s) and re.search(r"빈칸|아래\s*폴더", s)]
        self.assertFalse(bad, "docs/hermes.md에 아래 폴더나 빈칸을 시험하지 못했다는 문장이 남아 있음: %s" % bad)

    def test_c6_session_launched_from_repo_top_folder(self):
        # C6: 세션은 제품 저장소 맨 위 폴더에서 띄운다(맨 위 파일의 표기 /…는 주 작업 폴더 기준이므로)
        keys = [together("세션… 제품 저장소… 맨 위 폴더… 띄운다(한 문장)",
                         r"세션", r"제품\s*저장소", r"맨\s*위\s*폴더|맨\s*위에서|최상위", LAUNCH_RE)]
        self.assert_together(units(self.text), keys, "세션은 제품 저장소 맨 위 폴더에서 띄운다는 문장이 없음")

    # test_c6_known_limit_root_glob_denies_lower_folder는 지웠다(execution-handoff-glob). "맨 위 글롭의 규칙은 맨 위 파일만
    # 허용한다"는 실측과 다르다. 바뀐 한계(글롭이 든 allowed_files의 할 일은 쓰기 규칙이 없어 거부된다)는
    # tests/test_skills_handoff_glob.py가 본다.

    def test_c6_evidence_isolation_test_has_new_notation(self):
        # C6("근거"가 실측과 맞다, 할 일 02 "근거의 격리 시험 줄에 이번 결과를 더한다"):
        # "근거" 절의 격리 시험 항목에 맨 위 파일의 새 표기 Edit(/…)의 결과가 있다
        self.assertTrue(self.evidence, "docs/hermes.md에 '근거' 절이 없음")
        keys = [kw("격리 시험"), kw("Edit(/ (맨 위 파일의 새 표기)", NEW_ROOT_RULE_RE)]
        self.assert_together(units(self.evidence), keys, "'근거' 절의 격리 시험 항목에 맨 위 파일의 새 표기 결과가 없음")


# --- 라. README "들어 있는 것" (할 일 02 "문서마다 넣을 것") ---

class ReadmeFileList(_Doc, unittest.TestCase):
    PATH = "README.md"

    def test_task02_file_list_has_new_test_files(self):
        # 할 일 02: "들어 있는 것" 목록에 이번 작업의 새 테스트 파일 둘(이름 뒤에 설명)
        listing = section(self.text, r"들어\s*있는\s*것")
        names = ("test_hb_needs_claude_root.py", "test_skills_handoff_fix.py")
        missing = [n for n in names if not lines_matching(listing, r"^\s*(tests/)?" + re.escape(n) + r"\s+\S")]
        self.assertFalse(missing, "README '들어 있는 것' 목록에 없는 테스트 파일(이름 뒤에 설명): %s" % missing)


if __name__ == "__main__":
    unittest.main()
