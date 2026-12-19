"""단계 문서와 안내서에 repairs, changes, --since 생략, needs의 값(C17)이 적혀 있는지 보는 문서 내용 테스트.

tests/test_skills_handoff.py의 방식이다. 낱말이 문서 어딘가에 한 번 나온 것만으로 통과하지 않게 범위를 먼저 좁히고
(절, 문단, 번호 항목, 표의 행, 줄), 그 안에 핵심 낱말이 함께 있는지 본다. 문장 전체를 글자 그대로 고정하지 않는다.
기대하는 영문 낱말(repairs, known_failed, changes, diff, base, head, since, tasks, --branch, --commit-message)은
모두 bin/hb.py에 실제로 있는 인자와 출력 칸의 이름이다.

범위를 가르는 법 (문서를 쓰는 쪽이 알아야 하는 것):

- 절: 제목 줄부터, 같거나 더 높은 수준의 다음 제목 앞까지다. 코드 울타리(```) 안의 '#' 줄은 제목으로 치지 않는다.
- 문단: (1) 빈 줄로 가른 덩어리, (2) 0열에서 시작하는 목록 항목 하나와 그 아래 들여 쓴 줄 전부,
  (3) 0열 표의 행 하나, (4) 0열 코드 울타리 하나. test_skills_handoff.py의 문단과 같다.
- 번호 항목: 절 안에서 "N. "로 시작하는 0열 목록 항목 하나(그 아래 들여 쓴 줄 포함). 평가와 검수 문서의 "순서" 1번, 2번이 이것이다.
- 줄: "한 줄"이라고 적힌 낱말은 줄바꿈 없이 한 줄 안에 함께 있어야 한다.
- 문장: 줄바꿈과, 마침표·물음표·느낌표 뒤의 빈칸에서 끊는다. "한 문장, 이 순서"는 한 문장 안에 그 순서로 있어야 한다.
- 개발 문서 "멈췄을 때" 표: 이유 칸(첫 칸)과 할 일 칸(나머지)을 따로 본다. 한 행 안에 다 있어야 한다.
- README는 높임말이라 끝말은 두 말씨를 모두 받는다(않는다/않습니다, 묻는다/묻습니다 등).

맨 아래 KeptAsIs 묶음만 지금 문서로도 통과한다(문서를 고칠 때 그대로 두어야 하는 것). 나머지는 문서가 고쳐져야 통과한다.
찾지 못하면 빈 값을 돌려주므로, 문서가 아직 고쳐지지 않았을 때도 가져오기 오류가 아니라 단언 실패로 끝난다.
실행: <python> -m pytest tests/test_skills_repair.py -rA
"""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))

FENCE = "```"
LIST_ITEM = re.compile(r"^([-*+]|\d+[.)])\s")
SENTENCE_END = re.compile(r"\n|(?<=[.?!])[)\"'`*_”’]*\s+")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def w(word):
    """영문 낱말 하나. 한글 조사가 바로 붙어도 맞도록(예: repairs가) 영문자 경계만 본다."""
    return r"(?<![A-Za-z_])" + re.escape(word) + r"(?![A-Za-z_])"


def tick(word):
    """백틱으로 싼 칸 이름 하나(`diff`, `base` 등). 다른 낱말 속의 글자로 통과하지 않게 한다."""
    return "`" + re.escape(word) + "`"


def kw(label, pat=None):
    """핵심 낱말 (보여 줄 이름, 정규식). 정규식을 주지 않으면 글자 그대로이되 빈칸은 있어도 없어도 된다."""
    if pat is None:
        pat = r"\s*".join(re.escape(part) for part in label.split(" "))
    return (label, pat)


def seq(label, *parts):
    """한 문장 안에 parts(정규식들)가 이 순서로 있어야 하는 핵심 낱말."""
    return (label, tuple(parts))


STOP_RE = r"멈(추|춘|춤|춥|춰)"
ASK_RE = r"묻는다|묻습니다|묻고|물어"
NOT_RE = r"않(는다|습니다|고|으며|는)"
REPAIRS = kw("repairs", w("repairs"))
NEEDS = kw("needs", w("needs"))
BRANCH = kw("--branch")
COMMIT_MESSAGE = kw("--commit-message")
UNRENDERED = kw("unrendered", w("unrendered"))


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
    """문단들(이 파일 맨 위 설명의 넷). tests/test_skills_handoff.py의 units와 같은 규칙이다."""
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


def numbered(text, no):
    """절 안에서 "<no>. "로 시작하는 0열 번호 항목(그 아래 들여 쓴 줄 포함). 없으면 ''."""
    for unit in units(text):
        if re.match(r"^%d[.)]\s" % no, unit):
            return unit
    return ""


def fenced_lines(text):
    """코드 울타리 속의 줄들(들여 쓴 울타리 포함)."""
    out, inside = [], False
    for line in text.splitlines():
        if line.lstrip().startswith(FENCE):
            inside = not inside
        elif inside:
            out.append(line)
    return out


def table_rows(text):
    """0열 표의 행들 [(행 전체, [칸, ...])]. 머리 줄과 구분 줄(---)도 들어 있다."""
    out = []
    for line in text.splitlines():
        if line.startswith("|"):
            out.append((line, [c.strip() for c in line.strip().strip("|").split("|")]))
    return out


def sentences(text):
    return [s for s in SENTENCE_END.split(text) if s.strip()]


def in_order(sentence, parts):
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


def lines_matching(text, *patterns):
    """모든 정규식이 같은 줄 안에서 맞는 줄들."""
    return [line for line in text.splitlines() if all(re.search(p, line) for p in patterns)]


class _Doc:
    """문서 하나를 읽는 바탕. unittest.TestCase와 함께 물려받아 쓴다."""
    PATH = None

    def setUp(self):
        self.text = read(self.PATH)

    def assert_together(self, blocks, keys, what):
        """keys가 모두 한 덩어리(문단, 항목, 행) 안에 함께 있어야 한다."""
        miss = closest(blocks, keys)
        self.assertFalse(miss, "%s: %s. 한 덩어리(문단, 0열 목록 항목 하나, 표의 행 하나) 안에 함께 있어야 하는 낱말 가운데, "
                               "가장 가까운 덩어리에도 없는 것: %s" % (self.PATH, what, miss))

    def assert_in(self, block, keys, what):
        """keys가 모두 block 안에 있어야 한다."""
        miss = lacking(block, keys)
        self.assertFalse(miss, "%s: %s. 없는 낱말: %s" % (self.PATH, what, miss))


# --- 가. 계획 문서 "할 일 목록": 선택 항목 repairs ---

class PlanRepairs(_Doc, unittest.TestCase):
    PATH = "skills/plan/SKILL.md"

    def setUp(self):
        super().setUp()
        tasks = section(self.text, r"^할\s*일\s*목록$")
        # `kind`, `allowed_files`, `check_args`처럼 `repairs`로 시작하는 0열 목록 항목
        self.items = [u for u in units(tasks) if re.match(r"^[-*]\s+`repairs`", u)]

    def test_repairs_is_optional_list_of_originally_broken_tests_to_fix(self):
        # C17 계획 문서: repairs의 뜻. 선택 항목이고, 이 할 일이 고칠, 바탕 검사에서 원래 깨져 있던 테스트의 이름 목록이다
        keys = [kw("선택"), kw("바탕 검사"), kw("원래 깨져 있던"), kw("고칠(고치는)", r"고칠|고치는"), kw("이름")]
        self.assert_together(self.items, keys, "'할 일 목록' 절에 `repairs`로 시작하는 항목(뜻)이 없음")

    def test_repairs_only_on_bug_tasks(self):
        # C17 계획 문서: kind가 bug인 할 일에만 적는다 (프로그램: "repairs는 버그(bug) 할 일에만 적을 수 있음")
        keys = [seq("bug … 에만(한 문장, 이 순서)", w("bug"), r"에만")]
        self.assert_together(self.items, keys, "`repairs` 항목에 'bug인 할 일에만 적는다'가 없음")

    def test_repairs_names_are_letters_of_baseline_record(self):
        # C17 계획 문서: 이름은 바탕 검사 기록(state.json의 baseline.broken)의 글자 그대로다
        keys = [kw("state.json"), kw("baseline.broken"), kw("글자 그대로")]
        self.assert_together(self.items, keys, "`repairs` 항목에 '이름은 state.json의 baseline.broken의 글자 그대로'가 없음")

    def test_repairs_unknown_before_baseline_is_left_out_and_asked_later(self):
        # C17 계획 문서: 바탕 검사 전이라 이름을 모르면 적지 않고, 개발에서 드러났을 때 사용자에게 물어 더한다
        # (사람이 승인한 계획에 적는 것이다. 지휘가 스스로 더하지 않는다)
        keys = [seq("모르면 … 적지 않…(한 문장, 이 순서)", r"모르면", r"적지\s*않"),
                seq("사용자에게 … 묻…(한 문장, 이 순서)", r"사용자에게", ASK_RE)]
        self.assert_together(self.items, keys, "`repairs` 항목에 '모르면 적지 않고, 드러났을 때 사용자에게 물어 더한다'가 없음")


# --- 나. 개발 문서 ---

class _Dev(_Doc):
    PATH = "skills/dev/SKILL.md"

    def setUp(self):
        super().setUp()
        self.calls = "\n".join(l for l in section(self.text, r"프로그램\s*부르는\s*법").splitlines()
                               if re.search(r"hb\.py", l))
        self.order = section(self.text, r"할\s*일\s*하나의\s*순서")
        self.stops = table_rows(section(self.text, r"멈췄을\s*때"))


class DevCalls(_Dev, unittest.TestCase):
    def test_changes_command_line(self):
        # C17 개발 문서 "프로그램 부르는 법": changes --work <작업 이름> 줄. changes가 받는 인자는 --work뿐이다
        hits = lines_matching(self.calls, r"--repo", r"\schanges\s+--work\s+<")
        self.assertTrue(hits, "개발 문서의 '프로그램 부르는 법' 절에 'hb.py --repo … changes --work <작업 이름>' 줄이 없음")
        bad = [h for h in hits if re.search(r"--task|--since|--phase|--stage", h)]
        self.assertFalse(bad, "changes 줄에 changes가 받지 않는 인자가 있음: %s" % bad)

    def test_needs_line_has_branch_and_commit_message(self):
        # C17 개발 문서 "프로그램 부르는 법": needs 줄에 --branch <이름> (기존 --commit-message와 함께)
        hits = lines_matching(self.calls, w("needs") + r"\s+--work", r"--stage", r"--branch\s+<", r"--commit-message\s+<")
        self.assertTrue(hits, "개발 문서의 needs 줄에 --branch <…>가 (--commit-message <…>와 함께) 없음")


class DevTaskOrder(_Dev, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.blocks = [u for u in units(self.order) if re.search(w("repairs"), u)]

    def test_repairs_task_writes_no_new_test_in_step_1_but_keeps_2_and_3(self):
        # C17 개발 문서 "할 일 하나의 순서": repairs가 든 할 일은 고칠 테스트가 이미 있으므로 새 테스트가 필요 없으면
        # 1번에서 테스트를 쓰지 않는다. 2번(실패 확인)과 3번(테스트 읽기)은 그대로 한다.
        # 건너뛰는 것(1번)과 그대로 하는 것(2번, 3번)이 한 문단에 있어야 한다
        keys = [REPAIRS, kw("새 테스트"), kw("쓰지 않(는다)", r"쓰지\s*" + NOT_RE),
                seq("2번 … 3번 … 그대로(한 문장, 이 순서)", r"2번", r"3번", r"그대로")]
        self.assert_together(self.blocks, keys, "'할 일 하나의 순서' 절에 repairs가 든 할 일의 순서가 없음")

    def test_repairs_task_reviewer_reads_criteria_of_existing_test(self):
        # C17 개발 문서: 검토자는 그 (이미 있는) 테스트가 맡은 완료 기준을 확인하는지 읽는다
        keys = [REPAIRS, kw("검토자"), kw("완료 기준"), kw("읽는다")]
        self.assert_together(self.blocks, keys, "'할 일 하나의 순서' 절에 'repairs 할 일에서 검토자는 그 테스트가 "
                                                "완료 기준을 확인하는지 읽는다'가 없음")


class DevStops(_Dev, unittest.TestCase):
    def rows(self, *reason_pats, without=()):
        """'멈췄을 때' 표에서 이유 칸(첫 칸)이 reason_pats에 모두 맞고 without에는 하나도 맞지 않는 행의 (이유, 할 일)."""
        return [(cells[0], " | ".join(cells[1:])) for _, cells in self.stops
                if all(re.search(p, cells[0]) for p in reason_pats)
                and not any(re.search(p, cells[0]) for p in without)]

    def known_failed_actions(self):
        # 이유 칸에 프로그램의 문구 "실패한 테스트가 없음"과 출력 칸 이름 known_failed가 함께 있는 행
        return [action for _, action in self.rows(r"실패한\s*테스트가\s*없음", w("known_failed"))]

    def test_known_failed_row_conductor_does_not_add_repairs_and_asks_user(self):
        # C17 개발 문서 "멈췄을 때": 실패 확인이 "실패한 테스트가 없음"이고 출력에 known_failed가 있을 때,
        # 지휘는 repairs를 스스로 더하지 않고 사용자에게 묻는다
        actions = self.known_failed_actions()
        self.assertTrue(actions, "멈췄을 때 표에 이유 칸이 '실패한 테스트가 없음'과 `known_failed`를 함께 적은 행이 없음")
        keys = [REPAIRS, kw("스스로 더하지 않(는다)", r"스스로\s*더하지\s*" + NOT_RE),
                seq("사용자에게 … 묻는다(한 문장, 이 순서)", r"사용자에게", ASK_RE)]
        self.assert_together(actions, keys, "known_failed 행의 할 일 칸에 'repairs를 스스로 더하지 않고 사용자에게 묻는다'가 없음")

    def test_known_failed_row_after_approval_records_and_takes_red_again(self):
        # C17 개발 문서: 승인받으면 tasks.json에 적고 INDEX.md에 승인 글을 남긴 뒤 실패 확인을 다시 받는다
        keys = [kw("승인"), kw("tasks.json"), kw("INDEX.md"),
                seq("실패 확인 … 다시(한 문장, 이 순서)", r"실패\s*확인", r"다시")]
        self.assert_together(self.known_failed_actions(), keys,
                             "known_failed 행의 할 일 칸에 '승인받으면 tasks.json에 적고 INDEX.md에 승인 글을 남긴 뒤 "
                             "실패 확인을 다시 받는다'가 없음")

    def test_known_failed_row_is_separate_from_plain_no_failure_row(self):
        # known_failed가 없는 "실패한 테스트가 없음"은 지금처럼 구현자가 테스트를 고친다. 두 경우가 한 행에 섞이면 안 된다:
        # known_failed 행의 할 일 칸에 "구현자가 테스트를 고친다"가 없어야 한다(원래 깨진 테스트를 약하게 고치는 길이 된다)
        actions = self.known_failed_actions()
        self.assertTrue(actions, "멈췄을 때 표에 이유 칸이 '실패한 테스트가 없음'과 `known_failed`를 함께 적은 행이 없음")
        bad = [a for a in actions if re.search(r"구현자가\s*테스트를\s*고친다", a)]
        self.assertFalse(bad, "known_failed 행의 할 일 칸에 '구현자가 테스트를 고친다'가 있음: %s" % bad)

    def test_wrong_repairs_row(self):
        # C17 개발 문서: repairs가 틀렸다는 이유로 멈췄을 때 할 일도 한 줄.
        # 이유 칸에 repairs가 있고 known_failed 행이 아닌 행. repairs는 사람이 승인한 계획에 적힌 것이므로
        # 지휘가 고쳐 넘어가지 않고 사용자에게 알리거나 묻는다
        rows = self.rows(w("repairs"), without=(w("known_failed"),))
        self.assertTrue(rows, "멈췄을 때 표에 이유 칸이 `repairs`가 틀렸다는 것인 행이 없음 (known_failed 행과 따로)")
        actions = [action for _, action in rows]
        self.assert_together(actions, [kw("사용자")], "repairs가 틀렸을 때의 행의 할 일 칸에 사용자에게 알린다(묻는다)가 없음")


# --- 다. 평가 문서 ---

class _Eval(_Doc):
    PATH = "skills/eval/SKILL.md"

    def setUp(self):
        super().setUp()
        self.promises = section(self.text, r"지키는\s*약속")
        self.step1 = numbered(section(self.text, r"^순서$"), 1)


class EvalChanges(_Eval, unittest.TestCase):
    def test_promise_allows_read_only_git_and_hb_changes_only(self):
        # C17 평가 문서 "지키는 약속": 명령은 읽기용 git 명령과 hb.py changes만 쓴다
        keys = [seq("읽기용 git 명령 … hb.py changes … 만 쓴다(한 문장, 이 순서)",
                    r"읽기용\s*git\s*명령", r"hb\.py`?\s+`?changes", r"만\s*(쓴다|씁니다)")]
        self.assert_together(units(self.promises), keys, "'지키는 약속' 절에 '읽기용 git 명령과 hb.py changes만 쓴다'가 없음")

    def test_promise_old_git_only_sentence_gone(self):
        # 옛 문장("명령은 읽기용 git 명령만 쓴다")이 그대로 남아 changes를 금지하는 것으로 읽히면 안 된다
        old = [u for u in units(self.text) if re.search(r"읽기용\s*git\s*명령만\s*쓴다", u)]
        self.assertFalse(old, "평가 문서에 '읽기용 git 명령만 쓴다'가 그대로 남아 있음(hb.py changes를 쓸 수 없게 읽힘)")

    def test_step1_reads_changes_through_diff_file_of_changes_output(self):
        # C17 평가 문서 "순서" 1번: 볼 변경은 changes를 돌려 그 출력의 diff가 가리키는 파일로 읽는다
        self.assertTrue(self.step1, "평가 문서의 '순서' 절에 1번 항목이 없음")
        hits = lines_matching(self.step1, r"볼\s*변경", w("changes"), tick("diff"), r"파일")
        self.assertTrue(hits, "평가 문서 '순서' 1번에 '볼 변경은 changes를 돌려 출력의 `diff`가 가리키는 파일로 읽는다'는 "
                              "한 줄이 없음")

    def test_step1_commits_are_base_and_head_of_output_in_40_letters(self):
        # C17 평가 문서 "순서" 1번: 시작 커밋과 평가 대상 커밋은 출력의 base와 head를 40자 그대로 적는다
        self.assertTrue(self.step1, "평가 문서의 '순서' 절에 1번 항목이 없음")
        hits = lines_matching(self.step1, r"시작\s*커밋", r"평가\s*대상\s*커밋", tick("base"), tick("head"), r"40자")
        self.assertTrue(hits, "평가 문서 '순서' 1번에 '시작 커밋과 평가 대상 커밋은 출력의 `base`와 `head`를 40자 그대로 "
                              "적는다'는 한 줄이 없음")

    def test_git_diff_with_exclude_removed(self):
        # C17 평가 문서: `git diff <시작 커밋> <평가 대상 커밋> -- . ':(exclude)…'` 줄은 뺀다
        # (needs --stage eval의 목록에서 없어진 명령이다. 문서에 남으면 세션이 권한 없는 명령을 부른다)
        self.assertNotRegex(self.text, r":\(exclude\)", "평가 문서에 `:(exclude)`가 든 명령이 남아 있음")
        self.assertFalse(lines_matching(self.text, r"git\s+diff\s+<시작\s*커밋>"),
                         "평가 문서에 'git diff <시작 커밋> …' 명령이 남아 있음")


# --- 라. 검수 문서 ---

class _Review(_Doc):
    PATH = "skills/review/SKILL.md"

    def setUp(self):
        super().setUp()
        order = section(self.text, r"^순서$")
        self.step1 = numbered(order, 1)
        self.step2 = numbered(order, 2)
        self.results = table_rows(section(self.text, r"^결과$"))

    def need_step1(self):
        self.assertTrue(self.step1, "검수 문서의 '순서' 절에 1번 항목이 없음")


class ReviewSince(_Review, unittest.TestCase):
    def test_step1_command_has_no_since(self):
        # C17 검수 문서 "순서" 1번: 명령에서 --since를 뺀 것이 기본이다. 울타리 속의 검수 명령 줄에 --since가 없다
        # (needs --stage review가 내는 명령과 글자가 같아야 권한이 맞는다)
        self.need_step1()
        cmds = [l for l in fenced_lines(self.step1) if re.search(r"hb\.py.*\sreview\s+--work", l)]
        self.assertTrue(cmds, "검수 문서 '순서' 1번의 코드 울타리에 'hb.py … review --work <작업 이름>' 명령이 없음")
        bad = [c for c in cmds if re.search(r"--since", c)]
        self.assertFalse(bad, "검수 문서 '순서' 1번의 명령에 --since가 남아 있음: %s" % bad)

    def test_step1_says_no_since_is_default_and_program_decides(self):
        # C17 검수 문서: --since를 주지 않는 것이 기본이다. 프로그램이 평가 기록 커밋에서 평가 대상 커밋을 정한다
        self.need_step1()
        keys = [seq("--since … 기본(한 문장, 이 순서)", r"--since", r"기본"),
                seq("프로그램 … 평가 기록 … 평가 대상 커밋 … 정한다(한 문장, 이 순서)",
                    r"프로그램", r"평가\s*기록", r"평가\s*대상\s*커밋", r"정한다|정합니다")]
        self.assert_in(self.step1, keys, "'순서' 1번에 '--since를 뺀 것이 기본이고 프로그램이 평가 기록 커밋에서 "
                                         "평가 대상 커밋을 정한다'가 없음")

    def test_step1_compares_output_since_with_eval_record(self):
        # C17 검수 문서: 출력의 since가 마지막 평가 기록(eval-NN.md)에 적힌 평가 대상 커밋과 같은지 본다
        # (적힌 것이 줄인 글자면 앞부분이 같은지)
        self.need_step1()
        keys = [seq("`since` … eval-NN.md(평가 기록) … 평가 대상 커밋 … 같은지(한 문장, 이 순서)",
                    tick("since"), r"eval-NN\.md|평가\s*기록", r"평가\s*대상\s*커밋", r"같은지"),
                kw("줄인"), kw("앞부분")]
        self.assert_in(self.step1, keys, "'순서' 1번에 '출력의 `since`가 평가 기록에 적힌 평가 대상 커밋과 같은지 본다"
                                         "(줄인 글자면 앞부분)'가 없음")

    def test_step1_stops_when_since_differs(self):
        # C17 검수 문서: 다르면 대조로 가지 않고 멈춘다. 2번(대조)의 "다르면 대조 결과를 버리고 멈춘다"로 통과하지 않게
        # 1번 항목 안에서만 본다
        self.need_step1()
        keys = [seq("다르면 … 대조 … 멈춘다(한 문장, 이 순서)", r"다르면", r"대조", STOP_RE)]
        self.assert_in(self.step1, keys, "'순서' 1번에 '(since가) 다르면 대조로 가지 않고 멈춘다'가 없음")

    def test_step1_gives_since_when_program_cannot_decide(self):
        # C17 검수 문서: 프로그램이 정하지 못해 멈추면(작업 폴더가 git 제외인 저장소 등) --since <커밋>으로 준다
        # (프로그램의 이유: "평가 대상 커밋을 정할 수 없음 … `--since`로 줘야 함")
        self.need_step1()
        keys = [seq("정하지 못…(정할 수 없…) … --since <…>(한 문장, 이 순서)",
                    r"정하지\s*못|정할\s*수\s*없", r"--since\s+<[^>\n]+>")]
        self.assert_in(self.step1, keys, "'순서' 1번에 '프로그램이 정하지 못해 멈추면 --since <커밋>으로 준다'가 없음")

    def test_result_table_retry_no_longer_requires_same_since(self):
        # C17 검수 문서 "결과": "같은 `--since`로 검수를 다시 한다"를 새 기본(--since 없이)에 맞게 고친다
        rows = [row for row, cells in self.results if re.match(r"검수\s*차단\(환경\)", cells[0])]
        self.assertTrue(rows, "검수 문서 '결과' 표에 '검수 차단(환경)' 행이 없음")
        self.assertTrue([r for r in rows if re.search(r"검수를\s*다시", r)],
                        "'검수 차단(환경)' 행에 '검수를 다시 한다'가 없음")
        bad = [r for r in rows if re.search(r"같은\s*`?--since`?로\s*검수를\s*다시", r)]
        self.assertFalse(bad, "'검수 차단(환경)' 행이 아직 '같은 --since로 검수를 다시 한다'임(기본은 --since 없이 부른다)")


class ReviewEvidence(_Review, unittest.TestCase):
    def test_repaired_test_passing_this_run_is_evidence(self):
        # C17 검수 문서 완료 기준표의 증거: "원래 깨져 있던 테스트는 증거가 될 수 없다" 뒤에,
        # 할 일이 repairs로 고친 테스트는 이번 실행에서 통과했으면 증거가 된다(출력의 tasks에 있다).
        # 예외는 원칙과 같은 줄에 있어야 한다(따로 떨어져 있으면 원칙만 읽힌다)
        self.assertTrue(self.step2, "검수 문서의 '순서' 절에 2번 항목이 없음")
        hits = lines_matching(self.step2, r"원래\s*깨져\s*있던\s*테스트는\s*증거가\s*될\s*수\s*없",
                              w("repairs"), r"이번\s*실행에서\s*통과", r"증거가\s*(된다|될\s*수\s*있)", tick("tasks"))
        self.assertTrue(hits, "검수 문서 '순서' 2번의 완료 기준표 줄에 '원래 깨져 있던 테스트는 증거가 될 수 없다' 뒤의 "
                              "'repairs로 고친 테스트는 이번 실행에서 통과했으면 증거가 된다'가 없음")


# --- 마. README ---

FILE_NAMES = ("test_hb_repairs.py", "test_hb_review_since.py", "test_hb_changes.py", "test_hb_needs_values.py",
              "test_skills_repair.py")


class ReadmeRepair(_Doc, unittest.TestCase):
    PATH = "README.md"

    def setUp(self):
        super().setUp()
        self.listing = section(self.text, r"들어\s*있는\s*것")
        # 파일 목록의 설명 글자(예: "… (changes: 평가가 읽을 변경 기록)")로 통과하지 않게 "들어 있는 것" 절은 뺀다
        self.body = self.text.replace(self.listing, "") if self.listing else self.text
        self.usage = "\n\n".join(sections(self.body, r"쓰는\s*법") + sections(self.body, r"세션을\s*띄우는\s*쪽의\s*규칙"))

    def test_file_list_has_new_test_files(self):
        # C17 README "들어 있는 것": 이번 작업의 새 테스트 파일들(tests/<이름> 뒤에 설명)
        missing = [n for n in FILE_NAMES
                   if not lines_matching(self.listing, r"^\s*tests/" + re.escape(n) + r"\s+\S")]
        self.assertFalse(missing, "README '들어 있는 것' 목록에 없는 테스트 파일(tests/<이름> 뒤에 설명): %s" % missing)

    def test_needs_values_branch_and_stage_commit_message(self):
        # C17 README: needs 설명에 --branch(계획 단계의 작업 브랜치)와 단계 커밋(계획·평가·검수)의 --commit-message.
        # "쓰는 법"이나 "세션을 띄우는 쪽의 규칙" 절의 한 문단에 있어야 한다
        keys = [NEEDS, BRANCH, COMMIT_MESSAGE, kw("브랜치"), kw("계획"), kw("평가"), kw("검수"), kw("커밋")]
        self.assert_together(units(self.usage), keys, "needs의 --branch와 단계 커밋의 --commit-message를 적은 문단이 없음")

    def test_needs_values_left_out_stay_unrendered(self):
        # C17 README: 값을 주지 않으면 자리 글자가 남고 unrendered다(주는 법과 같은 문단에)
        keys = [BRANCH, COMMIT_MESSAGE, seq("주지 않으면 … unrendered(한 문장, 이 순서)", r"주지\s*않으면", w("unrendered"))]
        self.assert_together(units(self.usage), keys, "값을 주지 않으면 unrendered로 남는다는 문장이 "
                                                      "--branch, --commit-message와 같은 문단에 없음")

    def test_changes_line(self):
        # C17 README: changes 한 줄. 평가가 읽을 변경 기록을 쓰는 명령이다
        keys = [kw("changes", w("changes")), kw("평가"), kw("변경 기록")]
        self.assert_together(units(self.body), keys, "README에 changes 명령(평가가 읽을 변경 기록)을 적은 문단이 없음")

    def test_repairs_line(self):
        # C17 README: repairs 한 줄. 원래 깨져 있던 테스트를 고치는 버그 할 일이 tasks.json에 적는 것이다
        keys = [REPAIRS, kw("원래 깨져 있던"), kw("tasks.json"), kw("bug(버그)", w("bug") + r"|버그")]
        self.assert_together(units(self.body), keys, "README에 repairs(원래 깨져 있던 테스트를 고치는 버그 할 일)를 적은 문단이 없음")


# --- 바. docs/hermes.md ---

class _Hermes(_Doc):
    PATH = "docs/hermes.md"

    def setUp(self):
        super().setUp()
        self.howto = section(self.text, r"권한을\s*실행\s*옵션에\s*넣는\s*법")
        self.unrendered = section(self.text, r"unrendered`?\s*항목")
        self.limits = "\n\n".join(sections(self.text, r"알려진\s*한계"))


class HermesNeedsValues(_Hermes, unittest.TestCase):
    def test_needs_command_has_branch(self):
        # C17 hermes: "권한을 실행 옵션에 넣는 법"의 needs 부르는 꼴(코드 울타리)에 --branch
        hits = [l for l in fenced_lines(self.howto)
                if re.search(w("needs") + r"\s+--work", l) and re.search(r"--branch\s+<", l)
                and re.search(r"--commit-message\s+<", l) and re.search(r"--format\s+claude", l)]
        self.assertTrue(hits, "docs/hermes.md '권한을 실행 옵션에 넣는 법'의 needs 명령에 --branch <…>가 없음")

    def test_fixable_inputs_include_plan_branch_and_stage_commits(self):
        # C17 hermes "`unrendered` 항목": 입력을 고쳐 다시 부르면 규칙으로 나오는 것에 계획의 브랜치(--branch)와
        # 단계 커밋(계획·평가·검수의 --commit-message)을 더한다
        blocks = [u for u in units(self.unrendered) if re.search(r"입력을\s*고쳐", u)]
        keys = [NEEDS, BRANCH, kw("브랜치"), COMMIT_MESSAGE, kw("계획"), kw("평가"), kw("검수")]
        self.assert_together(blocks, keys, "'unrendered 항목' 절의 '입력을 고쳐 needs를 다시 부르면' 문단에 계획의 브랜치와 "
                                           "단계 커밋이 없음")

    def test_no_fixable_input_sentence_is_rewritten(self):
        # C17 hermes: "값의 자리가 든 명령과 평가의 `:(exclude)`는 고칠 입력이 없어 unrendered로 남는다"를 고친다.
        # 이제 값은 --branch, --commit-message로 줄 수 있고, 평가의 :(exclude)는 명령에서 없어졌다
        self.assertTrue(self.unrendered, "docs/hermes.md에 '`unrendered` 항목' 절이 없음")
        old = [u for u in units(self.unrendered) if re.search(r"고칠\s*입력이\s*없어", u)]
        self.assertFalse(old, "'unrendered 항목' 절에 '고칠 입력이 없어 unrendered로 남는다'가 그대로 남아 있음")
        self.assertNotRegex(self.unrendered, r":\(exclude\)",
                            "'unrendered 항목' 절에 평가의 `:(exclude)`가 남아 있음(명령에서 없어졌다)")


class HermesLimits(_Hermes, unittest.TestCase):
    def test_placeholder_limit_names_what_stays_and_how_to_give(self):
        # C17 hermes "알려진 한계"의 값의 자리 항목: 값을 주지 않으면 계획의 git switch -c <작업 브랜치>와
        # 계획·평가·검수 단계의 커밋이 unrendered로 남고, --branch와 --commit-message로 주면 규칙으로 나온다
        keys = [kw("git switch -c <작업 브랜치>", r"git\s+switch\s+-c\s+<작업 브랜치>"),
                kw("계획"), kw("평가"), kw("검수"), kw("커밋"), UNRENDERED,
                seq("주지 않으면 … 남…(한 문장, 이 순서)", r"주지\s*않으면", r"남"),
                seq("--branch … --commit-message … 규칙(한 문장, 이 순서)", r"--branch", r"--commit-message", r"규칙")]
        self.assert_together(units(self.limits), keys, "'알려진 한계' 절의 값의 자리 항목이 '주지 않으면 남고, 주면 규칙으로 "
                                                       "나온다'로 고쳐지지 않음")

    def test_placeholder_limit_still_shows_unrendered_to_user(self):
        # C17 hermes: 그 항목의 처리는 지금처럼 unrendered를 사용자에게 보이고 사람이 정한 대로 한다
        # (값을 줄 길이 생겼다고 이 처리가 없어지지 않는다). 값의 자리 항목과 같은 문단이어야 한다
        keys = [kw("--branch"), UNRENDERED, kw("사용자에게 보이"), kw("사람이 정한")]
        self.assert_together(units(self.limits), keys, "'알려진 한계' 절의 값의 자리 항목에 'unrendered를 사용자에게 보이고 "
                                                       "사람이 정한 대로 한다'가 없음")

    def test_eval_diff_and_review_since_are_gone_from_commands(self):
        # C17 hermes: 평가의 변경 비교와 검수의 --since는 명령에서 없어졌다
        keys = [kw("변경 비교"), kw("--since"), kw("없어졌(없어짐, 없앴)", r"없어졌|없어짐|없앴")]
        self.assert_together(units(self.limits), keys, "'알려진 한계' 절에 '평가의 변경 비교와 검수의 --since는 명령에서 "
                                                       "없어졌다'가 없음")

    def test_old_placeholder_limit_text_is_gone(self):
        # 풀린 것이 한계로 남아 있으면 안 된다: 평가의 git diff <시작 커밋> …, 검수의 review --since <마지막 평가의 대상 커밋>,
        # "꼭 맞게 지나게 줄 길은 만들지 않았다"
        gone = [("git diff <시작 커밋>", r"git\s+diff\s+<시작 커밋>"),
                ("review --since <마지막 평가의 대상 커밋>", r"review\s+--since\s+<마지막 평가의 대상 커밋>"),
                ("줄 길은 만들지 않았다", r"줄\s*길은\s*만들지\s*않았")]
        left = [label for label, pat in gone if re.search(pat, self.limits)]
        self.assertFalse(left, "docs/hermes.md '알려진 한계' 절에 이미 풀린 한계의 옛 글자가 남아 있음: %s" % left)

    def test_remaining_limit_commands_not_in_needs_list(self):
        # C17 hermes "알려진 한계"에 남은 것 한 항목: 개발 문서의 "테스트 정정"과 준비 데이터 정정의 바탕 갈래에서 쓰는
        # 명령은 needs 목록에 없다. --since <커밋>을 직접 주는 검수 명령도 규칙이 없다
        keys = [kw("테스트 정정"), kw("준비 데이터 정정"), kw("바탕 갈래"), NEEDS,
                kw("목록에 없(다)", r"목록에\s*없"), kw("--since <커밋>", r"--since\s+<커밋>"),
                kw("규칙이 없(다)(나오지 않는다)", r"규칙이\s*(없|나오지\s*않)")]
        self.assert_together(units(self.limits), keys, "'알려진 한계' 절에 남은 것(테스트 정정·바탕 갈래의 명령은 needs 목록에 "
                                                       "없음, --since <커밋>을 직접 주는 검수 명령은 규칙이 없음) 항목이 없음")


# --- 사. docs/other-agents.md ---

class OtherAgentsNeedsValues(_Doc, unittest.TestCase):
    PATH = "docs/other-agents.md"

    def test_needs_call_has_branch_and_commit_message(self):
        # C17 other-agents: "세션을 띄우는 쪽의 규칙" 절의 needs 부르는 꼴(한 줄)에 --branch, --commit-message
        rules = section(self.text, r"세션을\s*띄우는\s*쪽의\s*규칙")
        hits = lines_matching(rules, w("needs") + r"\s+--work", r"--stage", r"--branch\s+<", r"--commit-message\s+<")
        self.assertTrue(hits, "docs/other-agents.md '세션을 띄우는 쪽의 규칙'의 needs 부르는 꼴에 --branch <…>와 "
                              "--commit-message <…>가 없음")


# --- 아. 지금 문서로도 통과하는 것 (문서를 고칠 때 그대로 두어야 하는 것) ---

class KeptAsIs(unittest.TestCase):
    """이 묶음의 테스트는 문서를 고치기 전에도 통과한다. 고친 뒤에도 그대로여야 하는 것만 본다."""

    def test_dev_call_list_has_no_review_command(self):
        # 할 일 본문: review는 개발 문서의 명령 목록에 없으므로 더하지 않는다
        calls = section(read("skills/dev/SKILL.md"), r"프로그램\s*부르는\s*법")
        self.assertFalse(lines_matching(calls, r"hb\.py", r"\sreview\s+--work"),
                         "개발 문서의 '프로그램 부르는 법'에 review 명령이 더해짐")

    def test_dev_plain_no_failure_row_kept(self):
        # known_failed 행을 더해도 기존 행(known_failed가 없는 경우)은 그대로다: 구현자가 테스트를 고친다
        rows = table_rows(section(read("skills/dev/SKILL.md"), r"멈췄을\s*때"))
        hits = [row for row, cells in rows if cells[0] == "준비 단계 오류, 전부 건너뜀, 실패한 테스트가 없음"
                and re.search(r"구현자가\s*테스트를\s*고친다", " | ".join(cells[1:]))]
        self.assertTrue(hits, "개발 문서 '멈췄을 때' 표의 기존 행(준비 단계 오류, 전부 건너뜀, 실패한 테스트가 없음)이 바뀜")

    def test_eval_still_does_not_run_tests_and_checks_status(self):
        # changes를 쓰게 돼도 평가는 테스트를 돌리지 않고, 1번에서 작업 폴더 밖의 변경을 본다
        text = read("skills/eval/SKILL.md")
        self.assertTrue(lines_matching(section(text, r"지키는\s*약속"), r"테스트를\s*돌리지\s*않는다"),
                        "평가 문서 '지키는 약속'에서 '테스트를 돌리지 않는다'가 없어짐")
        self.assertRegex(numbered(section(text, r"^순서$"), 1), r"git status --porcelain",
                         "평가 문서 '순서' 1번에서 git status --porcelain이 없어짐")

    def test_review_evidence_rule_kept(self):
        # repairs의 예외를 더해도 원칙은 그대로다: 원래 깨져 있던 테스트는 증거가 될 수 없다
        text = read("skills/review/SKILL.md")
        self.assertTrue(lines_matching(text, r"원래\s*깨져\s*있던\s*테스트는\s*증거가\s*될\s*수\s*없다"),
                        "검수 문서에서 '원래 깨져 있던 테스트는 증거가 될 수 없다'가 없어짐")

    def test_review_stop_after_eval_change_kept(self):
        # --since를 생략해도 "평가 뒤에 바뀐 것이 있으면 평가부터 다시" 관문은 그대로다
        rows = table_rows(section(read("skills/review/SKILL.md"), r"막혔을\s*때"))
        hits = [row for row, cells in rows if re.search(r"평가\s*뒤에\s*바뀐\s*것이\s*있음", cells[0])
                and re.search(r"평가부터\s*다시", " | ".join(cells[1:]))]
        self.assertTrue(hits, "검수 문서 '막혔을 때' 표에서 '평가 뒤에 바뀐 것이 있음 -> 평가부터 다시' 행이 없어짐")


if __name__ == "__main__":
    unittest.main()
