"""글롭이 든 쓰기 규칙의 실측(C4)과 계획 문서·README의 안내(C5)가 문서에 적혀 있는지 보는 문서 내용 테스트.

tests/test_skills_handoff_fix.py처럼 문서의 문장을 읽는다. 낱말이 문서 어딘가에 한 번 나온 것만으로 통과하지 않게
범위를 먼저 좁히고(절, 문단, 문장), 그 안에 핵심 낱말이 함께 있는지 본다. 문장 전체를 글자 그대로 고정하지 않는다.
도우미는 그 파일에서 옮겨 왔다(그 파일이 바뀌어도 이 파일이 깨지지 않게 가져다 쓰지 않는다).

범위를 가르는 법 (문서를 쓰는 쪽이 알아야 하는 것):

- 절: 제목 줄부터, 같거나 더 높은 수준의 다음 제목 앞까지다. 같은 이름의 절이 여럿이면("알려진 한계", "근거") 모두 합쳐 본다.
- 문단: 빈 줄로 가른 덩어리, 0열에서 시작하는 목록 항목 하나(그 아래 들여 쓴 줄 포함), 0열 표의 행 하나, 0열 코드 울타리 하나.
- 문장: 문단을 줄바꿈과, 마침표·물음표·느낌표 뒤의 빈칸에서 끊은 것이다.
  "한 문장"이라고 적힌 낱말은 한 줄의 한 문장 안에 함께 있어야 한다. "이 순서"라고 적힌 것은 그 순서여야 한다.
- 실측의 문장은 `Edit(/s*)` … `sub/a.py` … 허용했다(허용됐다)의 순서다. `sub/a.py`와 "허용" 사이에 "거부"가 끼면 안 되고,
  "허용하는지", "허용됐는지", "허용되지 않았다"로는 통과하지 않는다.
- 없어야 하는 문장은 문서 전체의 문장에서 찾는다. "규칙이 되지 않는다"처럼 부정한 문장은 걸리지 않는다
  (맨 위/allowed_files라는 말과 "규칙이 된다" 사이에 않·못·아니가 없을 때만 걸린다).

이 파일의 테스트는 모두 문서가 고쳐져야 통과한다. 찾지 못하면 빈 값을 돌려주므로 가져오기 오류가 아니라 단언 실패로 끝난다.
실행: <python> -m pytest tests/test_skills_handoff_glob.py -rA
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))

FENCE = "```"
LIST_ITEM = re.compile(r"^([-*+]|\d+[.)])\s")
# 문장이 끝나는 곳: 줄바꿈, 또는 마침표·물음표·느낌표(뒤에 닫는 따옴표·괄호·강조 글자가 붙을 수 있다) 뒤의 빈칸
SENTENCE_END = re.compile(r"\n|(?<=[.?!])[)\"'`*_”’]*\s+")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def w(word):
    """영문 낱말 하나. 한글 조사가 바로 붙어도 맞도록 영문자 경계만 본다."""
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
    """한 문장, 순서는 가리지 않는다."""
    return (label, _Together(parts))


S_STAR_RE = r"Edit\(/s\*\)"
SUB_FILE_RE = r"sub/a\.py"
GLOB_IN_RE = r"글롭이\s*(든|있는)"
ALLOWED_FILES = w("allowed_files")
UNRENDERED = w("unrendered")
WRITE_NAME_RE = r"파일\s*이름을\s*그대로\s*적"
NOT_BETWEEN = r"(?:(?!않|못|아니).)*?"  # 사이에 부정하는 말이 없다
BECOMES_RULE_RE = r"규칙(이|으로)\s*(된다|됩니다|낸다|냅니다|나온다|나옵니다|나간다|나갑니다)"
# 실측: `Edit(/s*)` … `sub/a.py` … 허용했다. sub/a.py와 허용 사이에 "거부"가 없고, "허용했는지"가 아니다
MEASURED = seq("Edit(/s*)… sub/a.py… 허용했다(허용됐다)(한 문장, 이 순서, 사이에 '거부' 없이)",
               S_STAR_RE, SUB_FILE_RE + r"(?:(?!거부).)*?허용(했|됐|되었)(?!는지|을지)")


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
    """문서 하나를 읽는 바탕. unittest.TestCase와 함께 물려받아 쓴다."""
    PATH = None

    def setUp(self):
        self.text = read(self.PATH)

    def assert_together(self, blocks, keys, what):
        """keys가 모두 한 문단 안에 함께 있어야 한다."""
        miss = closest(blocks, keys)
        self.assertFalse(miss, "%s: %s. 한 문단(0열 목록 항목 하나, 표의 행 하나) 안에 함께 있어야 하는 낱말 가운데, "
                               "가장 가까운 문단에도 없는 것: %s" % (self.PATH, what, miss))


# --- 가. docs/hermes.md의 글롭 실측 (C4) ---

class HermesGlob(_Doc, unittest.TestCase):
    PATH = "docs/hermes.md"

    def setUp(self):
        super().setUp()
        self.notation = section(self.text, r"확인된\s*표기")
        self.unrendered = section(self.text, r"unrendered`?\s*항목")
        self.limits = "\n\n".join(sections(self.text, r"알려진\s*한계"))
        self.evidence = "\n\n".join(sections(self.text, r"^근거"))

    # -- 있어야 하는 것 --

    def test_c4_measured_s_star_allowed_file_under_folder(self):
        # C4: "확인된 표기"나 "알려진 한계"의 한 문단에, Edit(/s*)가 sub/a.py 쓰기를 허용했다는 실측(한 문장)과
        # 그것이 전달받은 실측이라는 말이 함께 있다. "허용하는지", "허용되지 않았다", "거부했다"로는 통과하지 않는다
        self.assertTrue(self.notation, "docs/hermes.md에 '확인된 표기' 절이 없음")
        self.assertTrue(self.limits, "docs/hermes.md에 '알려진 한계' 절이 없음")
        keys = [MEASURED, kw("전달받은(실측)", r"전달받|실측")]
        self.assert_together(units(self.notation) + units(self.limits), keys,
                             "'확인된 표기'나 '알려진 한계'에 Edit(/s*)가 sub/a.py 쓰기를 허용했다는 전달받은 실측 문단이 없음")

    def test_c4_notation_keeps_star_py_result_beside_s_star(self):
        # C4(할 일 02 "확인된 표기"): Edit(/*.py)가 a.py를 허용하고 sub/a.py를 거부한 시험은 남기되,
        # Edit(/s*)의 실측을 같은 항목에 함께 적는다. 그래서 글롭이 든 allowed_files는 unrendered("글롭이 든 쓰기 경로")다
        self.assertTrue(self.notation, "docs/hermes.md에 '확인된 표기' 절이 없음")
        keys = [seq("Edit(/*.py)… sub/a.py… 거부(한 문장, 이 순서)", r"Edit\(/\*\.py\)", SUB_FILE_RE, r"거부"),
                MEASURED,
                together("글롭이 든… allowed_files… unrendered(한 문장)", GLOB_IN_RE, ALLOWED_FILES, UNRENDERED),
                kw("글롭이 든 쓰기 경로")]
        self.assert_together(units(self.notation), keys,
                             "'확인된 표기' 절에 Edit(/*.py)의 시험 결과와 Edit(/s*)의 실측, "
                             "글롭이 든 allowed_files는 unrendered라는 말이 함께 든 항목이 없음")

    def test_c4_notation_slash_glob_only_work_folder_three_are_rules(self):
        # C4(할 일 02 "확인된 표기"): 슬래시가 든 경로의 글롭은 작업 폴더의 셋(tasks/*.md, eval-*.md, review-*.md)만
        # Edit(./<경로>) 규칙이 되고, allowed_files의 글롭은 규칙이 되지 않는다. 한 항목에 있다
        self.assertTrue(self.notation, "docs/hermes.md에 '확인된 표기' 절이 없음")
        keys = [kw("작업 폴더"), kw("tasks/*.md"), kw("eval-*.md"), kw("review-*.md"), kw("Edit(./", r"Edit\(\./"),
                seq("allowed_files… 글롭… 규칙이 되지 않(규칙으로 내지 않, 규칙이 못 되)(한 문장, 이 순서)",
                    ALLOWED_FILES, r"글롭", r"규칙(이|으로)\s*(되지\s*않|내지\s*않|못\s*되|나오지\s*않)")]
        self.assert_together(units(self.notation), keys,
                             "'확인된 표기' 절에 작업 폴더의 글롭 셋만 규칙이 되고 allowed_files의 글롭은 "
                             "규칙이 되지 않는다는 항목이 없음")

    def test_c4_glob_allowed_files_unrendered_write_file_names(self):
        # C4: 글롭이 든 allowed_files는 unrendered이고(한 문장), 파일 이름을 그대로 적는다는 말이 한 문단에 있다
        keys = [together("글롭이 든… allowed_files… unrendered(한 문장)", GLOB_IN_RE, ALLOWED_FILES, UNRENDERED),
                kw("파일 이름을 그대로 적", WRITE_NAME_RE)]
        self.assert_together(units(self.text), keys,
                             "글롭이 든 allowed_files는 unrendered이고 파일 이름을 그대로 적는다는 문단이 없음")

    def test_c4_unrendered_section_write_names_and_call_needs_again(self):
        # C4: "`unrendered` 항목" 절의, 입력을 고쳐 needs를 다시 부르면 규칙으로 나오는 것을 적은 항목에
        # 글롭이 든 allowed_files는 파일 이름을 그대로 적는다(한 문장)가 있다
        self.assertTrue(self.unrendered, "docs/hermes.md에 '`unrendered` 항목' 절이 없음")
        keys = [seq("needs… 다시 부(한 문장, 이 순서)", w("needs"), r"다시\s*부"),
                together("글롭이 든… allowed_files… 파일 이름을 그대로 적(한 문장)",
                         GLOB_IN_RE, ALLOWED_FILES, WRITE_NAME_RE)]
        self.assert_together(units(self.unrendered), keys,
                             "'`unrendered` 항목' 절에 글롭이 든 allowed_files는 파일 이름을 그대로 적어 "
                             "needs를 다시 부른다는 항목이 없음")

    def test_c4_known_limit_glob_task_write_denied_in_dontask(self):
        # C4(할 일 02 "알려진 한계"): 글롭이 든 allowed_files의 할 일은 쓰기 규칙이 없어 dontAsk에서 쓰기가 거부된다.
        # "알려진 한계" 절의 한 항목에 있다
        self.assertTrue(self.limits, "docs/hermes.md에 '알려진 한계' 절이 없음")
        keys = [together("글롭이 든… allowed_files(한 문장)", GLOB_IN_RE, ALLOWED_FILES),
                kw("쓰기 규칙"), kw("dontAsk", w("dontAsk")), kw("거부"), kw("unrendered", UNRENDERED)]
        self.assert_together(units(self.limits), keys,
                             "'알려진 한계' 절에 글롭이 든 allowed_files의 할 일은 쓰기 규칙이 없어 "
                             "dontAsk에서 쓰기가 거부된다는 항목이 없음")

    def test_c4_known_limit_literal_bracket_is_unrendered(self):
        # C4(할 일 02 "알려진 한계"): 글자 그대로의 대괄호가 든 경로는 이제 규칙으로 나가지 않고 unrendered다
        self.assertTrue(self.limits, "docs/hermes.md에 '알려진 한계' 절이 없음")
        keys = [kw("대괄호"), kw("app/[id]/page.tsx"), kw("unrendered", UNRENDERED)]
        self.assert_together(units(self.limits), keys,
                             "'알려진 한계' 절에 글자 그대로의 대괄호가 든 경로는 unrendered라는 항목이 없음")
        old = [s for s in sentences(self.text)
               if re.search(r"대괄호", s) and re.search(r"규칙으로\s*(나가고|나간다|나가며|나갑니다)", s)]
        self.assertFalse(old, "docs/hermes.md에 대괄호가 든 경로가 규칙으로 나간다는 문장이 남아 있음: %s" % old)

    def test_c4_known_limit_work_folder_glob_rules_kept_and_may_open_folder(self):
        # C4(할 일 02 "알려진 한계"의 새 항목): 작업 폴더 안의 글롭 규칙 셋은 그대로이고,
        # 같은 이유로 그 이름에 맞는 폴더 아래까지 열릴 수 있다
        self.assertTrue(self.limits, "docs/hermes.md에 '알려진 한계' 절이 없음")
        keys = [kw("작업 폴더"), kw("글롭"), kw("tasks/*.md"), kw("eval-*.md"), kw("review-*.md"), kw("그대로"),
                kw("폴더 아래까지 열릴 수 있(열린다)", r"아래(까지|도|가)?\s*(모두\s*)?열(릴|린|림)")]
        self.assert_together(units(self.limits), keys,
                             "'알려진 한계' 절에 작업 폴더 안의 글롭 규칙 셋은 그대로이고 그 이름에 맞는 폴더 아래까지 "
                             "열릴 수 있다는 항목이 없음")

    def test_c4_known_limit_plain_path_naming_folder_not_tested(self):
        # C4(할 일 02 "알려진 한계"의 새 항목): 글롭이 없는 경로가 폴더를 가리키는 경우는 시험하지 않았다
        self.assertTrue(self.limits, "docs/hermes.md에 '알려진 한계' 절이 없음")
        keys = [together("글롭이 없는… 폴더를 가리키… 시험하지 않(시험한 적이 없)(한 문장)",
                         r"글롭이\s*없는", r"폴더를\s*가리키", r"시험하지\s*않|시험한\s*적이\s*없")]
        self.assert_together(units(self.limits), keys,
                             "'알려진 한계' 절에 글롭이 없는 경로가 폴더를 가리키는 경우는 시험하지 않았다는 항목이 없음")

    def test_c4_evidence_isolation_item_has_s_star(self):
        # C4: "근거" 절의 격리 시험 항목(그 줄)에 Edit(/s*)가 sub/a.py를 허용했다는 실측이 있다.
        # 근거의 줄은 명사로 끝나므로("허용", "거부") 끝말은 가리지 않되, "허용하지/허용되지/허용하는지"는 받지 않는다
        self.assertTrue(self.evidence, "docs/hermes.md에 '근거' 절이 없음")
        items = lines_matching(self.evidence, r"^\s*[-*+]\s*격리\s*시험")
        self.assertTrue(items, "docs/hermes.md '근거' 절에 '격리 시험'으로 시작하는 목록 항목이 없음")
        parts = (S_STAR_RE, SUB_FILE_RE + r"(?:(?!거부).)*?허용(?!하지|되지|하는지|됐는지|했는지)")
        found = [s for line in items for s in sentences(line) if in_order(s, parts)]
        self.assertTrue(found, "docs/hermes.md '근거' 절의 격리 시험 항목에 Edit(/s*)가 sub/a.py를 허용했다는 "
                               "문장(Edit(/s*)… sub/a.py… 허용, 이 순서, 사이에 '거부' 없이)이 없음")

    # -- 없어야 하는 것 --

    def test_c4_no_sentence_root_file_only_allowed(self):
        # C4: "맨 위 글롭의 규칙은 맨 위 파일만 허용한다"가 없다. "맨 위 파일만 허용"이 든 문장이 문서 어디에도 없다
        # ("근거"의 "Edit(/*.py)…는 맨 위 파일만 허용하고"도 같은 말이므로 시험 결과(a.py 허용, sub/a.py 거부)로 적는다)
        bad = [s for s in sentences(self.text) if re.search(r"맨\s*위\s*파일만\s*허용", s)]
        self.assertFalse(bad, "docs/hermes.md에 '맨 위 파일만 허용'이 든 문장이 남아 있음: %s" % bad)

    def test_c4_no_sentence_root_star_becomes_rule(self):
        # C4: 맨 위(슬래시가 없는) 경로의 글롭 `*`가 규칙이 된다는 문장이 없다.
        # "규칙이 되지 않는다"처럼 부정한 문장은 걸리지 않는다
        pat = r"(맨\s*위|슬래시가\s*없)" + NOT_BETWEEN + r"`\*`" + NOT_BETWEEN + BECOMES_RULE_RE
        bad = [s for s in sentences(self.text) if re.search(pat, s)]
        self.assertFalse(bad, "docs/hermes.md에 맨 위 경로의 글롭 `*`가 규칙이 된다는 문장이 남아 있음: %s" % bad)

    def test_c4_no_sentence_allowed_files_glob_becomes_rule(self):
        # C4: allowed_files의 글롭이 규칙이 된다는 문장이 없다(슬래시가 든 것도).
        # "allowed_files의 글롭은 규칙이 되지 않는다"는 걸리지 않는다
        pat = ALLOWED_FILES + NOT_BETWEEN + r"글롭" + NOT_BETWEEN + BECOMES_RULE_RE
        bad = [s for s in sentences(self.text) if re.search(pat, s)]
        self.assertFalse(bad, "docs/hermes.md에 allowed_files의 글롭이 규칙이 된다는 문장이 남아 있음: %s" % bad)

    def test_c4_no_reason_root_glob_unconfirmed(self):
        # C4(할 일 02 "`*` 밖의 글롭… 항목은 위 항목에 합친다", 설명서 예외 상황 "이유는 '글롭이 든 쓰기 경로' 하나로 바뀐다"):
        # 예전 이유 글자("맨 위 경로의 글롭 표기 미확인", "…글롭과 빈칸이 함께 든 표기 미확인")가 남아 있지 않다
        bad = [s for s in sentences(self.text) if re.search(r"맨\s*위\s*경로의\s*글롭[^\"”]{0,20}표기\s*미확인", s)]
        self.assertFalse(bad, "docs/hermes.md에 예전 unrendered 이유(맨 위 경로의 글롭 … 표기 미확인)가 남아 있음: %s" % bad)


# --- 나. 계획 문서의 allowed_files 줄 (C5) ---

class PlanAllowedFiles(_Doc, unittest.TestCase):
    PATH = "skills/plan/SKILL.md"

    def test_c5_allowed_files_line_says_glob_gets_no_write_rule(self):
        # C5: "할 일 목록" 절의 allowed_files 줄(목록 항목)에, 세션을 실행 옵션으로 띄울 때(needs)
        # 글롭이 든 경로는 쓰기 규칙이 나오지 않는다는 문장이 있다. 기존 말(파일 이름을 그대로 적는다)도 그대로다
        tasks = section(self.text, r"^할\s*일\s*목록")
        self.assertTrue(tasks, "skills/plan/SKILL.md에 제목이 '할 일 목록'인 절이 없음")
        items = [u for u in units(tasks) if re.match(r"^[-*+]\s*`allowed_files`", u)]
        self.assertEqual(len(items), 1, "skills/plan/SKILL.md '할 일 목록' 절에 `allowed_files`로 시작하는 목록 항목이 "
                                        "하나가 아님(찾은 수: %d)" % len(items))
        keys = [seq("글롭… 쓰기 규칙… 나오지 않(한 문장, 이 순서)", r"글롭", r"쓰기\s*규칙", r"나오지\s*않"),
                kw("실행 옵션(또는 needs)", r"실행\s*옵션|" + w("needs")),
                kw("파일 이름을 그대로 적", WRITE_NAME_RE)]
        miss = lacking(items[0], keys)
        self.assertFalse(miss, "skills/plan/SKILL.md '할 일 목록'의 allowed_files 줄에 없는 낱말: %s" % miss)


# --- 다. README "들어 있는 것" (C5) ---

class ReadmeFileList(_Doc, unittest.TestCase):
    PATH = "README.md"

    def test_c5_file_list_has_new_test_files(self):
        # C5: "들어 있는 것" 목록에 이번 작업의 새 테스트 파일 둘(이름 뒤에 설명)
        listing = section(self.text, r"들어\s*있는\s*것")
        self.assertTrue(listing, "README.md에 '들어 있는 것' 절이 없음")
        names = ("test_hb_needs_claude_glob.py", "test_skills_handoff_glob.py")
        missing = [n for n in names if not lines_matching(listing, r"^\s*tests/" + re.escape(n) + r"\s+\S")]
        self.assertFalse(missing, "README '들어 있는 것' 목록에 없는 테스트 파일(tests/<이름> 뒤에 설명): %s" % missing)

    def test_c5_file_list_keeps_earlier_test_files(self):
        # 건드리면 안 되는 것: 앞 작업의 테스트 파일 줄이 그대로 있다. (지금 문서로도 통과한다. 회귀 방지)
        listing = section(self.text, r"들어\s*있는\s*것")
        names = ("test_hb_needs_claude.py", "test_hb_needs_claude_root.py", "test_skills_handoff.py",
                 "test_skills_handoff_fix.py")
        missing = [n for n in names if not lines_matching(listing, r"^\s*tests/" + re.escape(n) + r"\s+\S")]
        self.assertFalse(missing, "README '들어 있는 것' 목록에서 빠진 테스트 파일: %s" % missing)


if __name__ == "__main__":
    unittest.main()
