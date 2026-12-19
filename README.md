# hb (새 판)

계획, 개발, 평가, 검수 네 단계로 일하는 개발 하네스입니다. AI는 한 번에 하나만 씁니다.

- **계획**: 설명서를 먼저 쓰고, 완료 기준에 번호를 붙이고, 작은 할 일로 나눠 승인받습니다. 결제, 권한, 개인정보, DB 구조 변경을 건드리면 영향, 범위와 환경, 확인 방법, 되돌리는 법을 적어 승인받고 그 범위 안에서 개발합니다. 실제 DB, 데이터, 비밀값, 운영 환경을 다루는 일은 개발 승인과 별도로 대상과 하는 일을 적어 승인받습니다.
- **개발**: 할 일마다 테스트를 먼저 쓰고 구현합니다. 통과 여부는 작은 프로그램이 직접 검사를 돌려 판정합니다. 테스트가 틀렸으면 구현을 빼 두고 테스트부터 다시 쓰며, 완료 기준 문장이 바뀔 때만 사람 승인을 받습니다.
- **평가**: 새 세션에서 바뀐 코드 전체를 읽고 "잘 만들었나"를 봅니다. 코드를 고치지 않고 테스트도 돌리지 않습니다. 꼭 고칠 것은 할 일로 더해 개발로 돌려보냅니다.
- **검수**: 새 세션에서 프로그램이 테스트를 전부 다시 돌리고, 완료 기준을 하나씩 대조해 "주문대로 다 됐나"를 봅니다. 평가를 받은 그 코드만 통과시킵니다.

흐름 전체의 그림은 [docs/flow.md](docs/flow.md)에 있습니다. 승인은 사람이 직접 쓴 메시지만 인정하고, 기록은 프로그램의 기록과 짧은 메모만 남기며, hb에 없는 절차·파일·역할은 만들지 않습니다.

제품마다 다른 정보(규칙, 검사 명령, 기록)는 그 저장소의 `.harness` 폴더에 둡니다. 이 폴더에는 제품 정보가 없습니다.

## 들어 있는 것

```
.claude-plugin/plugin.json   Claude Code가 읽는 이름표
skills/plan/SKILL.md         계획 문서
skills/dev/SKILL.md          개발 문서
skills/eval/SKILL.md         평가 문서
skills/review/SKILL.md       검수 문서
agents/implementer.md        구현자 지침
agents/reviewer.md           검토자 지침 (읽기 도구만)
bin/hb.py                    작은 프로그램 (Python 표준 라이브러리만)
docs/hermes.md               Hermes Agent에서 쓰는 법
docs/other-agents.md         그 밖의 에이전트(OpenClaw 등)에서 쓰는 법
docs/flow.md                 흐름 한눈에 (사람이 보는 지도)
tests/test_hb.py             프로그램의 테스트 (pytest 쪽)
tests/test_hb_jest.py        프로그램의 테스트 (jest 쪽)
tests/test_hb_gradle.py      프로그램의 테스트 (gradle 쪽)
tests/test_hb_xcodebuild.py  프로그램의 테스트 (xcodebuild 쪽)
tests/test_hb_review.py      프로그램의 테스트 (검수 검사)
tests/test_hb_preflight.py   프로그램의 테스트 (시작 전 검증)
tests/test_skills_preflight.py  문서의 테스트 (시작 전 검증 연계)
tests/test_hb_red_history.py    프로그램의 테스트 (실패 확인 기록 보존, 검사 기록의 이름 목록)
tests/test_hb_setup_fix.py      프로그램의 테스트 (할 일의 준비 데이터 정정, pytest 쪽)
tests/test_hb_setup_fix_jest.py  프로그램의 테스트 (할 일의 준비 데이터 정정, jest 쪽)
tests/test_hb_setup_fix_baseline.py  프로그램의 테스트 (바탕 검사의 준비 데이터 정정, pytest 쪽)
tests/test_hb_setup_fix_baseline_jest.py  프로그램의 테스트 (바탕 검사의 준비 데이터 정정, jest 쪽)
tests/test_skills_setup_fix.py  문서의 테스트 (준비 데이터 정정)
tests/test_hb_needs.py          프로그램의 테스트 (필요 권한 목록: 틀과 계획·평가·검수 단계)
tests/test_hb_needs_dev.py      프로그램의 테스트 (필요 권한 목록: 개발 단계의 할 일별·역할별 목록, 부가 검사 항목)
tests/test_hb_needs_claude.py   프로그램의 테스트 (필요 권한 목록: Claude Code 실행 옵션 표기, 받은 권한 대조)
tests/test_skills_handoff.py    문서의 테스트 (권한 전달과 업무 전달 규칙)
tests/test_hb_needs_claude_root.py  프로그램의 테스트 (필요 권한 목록: 맨 위 파일의 쓰기 규칙)
tests/test_skills_handoff_fix.py    문서의 테스트 (개발을 처음 시작할 때의 순서와 실측 결과)
tests/test_hb_needs_claude_glob.py  프로그램의 테스트 (필요 권한 목록: 글롭이 든 쓰기 경로는 규칙으로 내지 않음)
tests/test_skills_handoff_glob.py   문서의 테스트 (글롭이 든 쓰기 규칙의 실측과 계획 문서의 안내)
tests/test_hb_repairs.py            프로그램의 테스트 (원래 깨져 있던 테스트를 고치는 할 일의 repairs)
tests/test_hb_review_since.py       프로그램의 테스트 (검수 검사에서 --since를 주지 않을 때)
tests/test_hb_changes.py            프로그램의 테스트 (changes: 평가가 읽을 변경 기록)
tests/test_hb_needs_values.py       프로그램의 테스트 (필요 권한 목록: 작업 브랜치 이름과 단계 커밋의 메시지 받기)
tests/test_skills_repair.py         문서의 테스트 (repairs, changes, --since 생략, needs에 주는 값)
```

## 쓰는 법 (Claude Code)

설치하지 않고 이 폴더를 불러옵니다.

```bash
cd <제품 저장소>
claude --plugin-dir <이 폴더의 경로>
```

세션 안에서 `/hb:plan`으로 계획을, `/hb:dev`로 개발을 시작합니다. 개발이 끝나면 새 창에서 `/hb:eval`로 평가를 받고, 평가 기록이 "검수로"를 내면 또 새 창에서 `/hb:review`로 검수를 받습니다. 올리기와 합치기는 사람이 합니다.

개발은 바탕 검사와 각 검사 전에 `hb.py preflight --work <작업 이름> [--task <번호>]`로 시작 전 검증을 합니다. 검사를 돌리지 않고 기록도 만들지 않으며, 돌려도 완료 증거가 안 되는 경우(환경, 증거 경로, 범위, 시간)에 `stop`을 냅니다. 결과는 `product`, `environment`, `aux` 세 칸으로 따로 내고, 이 판정은 통과 증거가 아닙니다.

테스트가 준비 데이터(입력 파일, 가짜 객체가 돌려주는 값, 실행 환경 설정 등) 때문에 실패하면 `hb.py setup-fix`로 준비 데이터 정정을 합니다. 준비 데이터만 고치고, 프로그램이 같은 인자로 고치기 전과 고친 뒤를 돌려 견주며, 새 검토자가 바뀐 줄에서 기대값과 검사 조건이 그대로인지 봅니다. 할 일의 실패 확인 뒤에 드러난 것(`--task <번호> --phase before`, `after`)과 바탕 검사에서 드러난 것(`--baseline`) 두 갈래가 있고, 어느 쪽이든 바탕 검사의 "원래 깨져 있던 것"과 검수의 판정은 그대로입니다.

바탕 검사에서 원래 깨져 있던 테스트를 고치는 버그 할 일은 `tasks.json`의 그 할 일에 `repairs`(고칠 테스트의 이름 목록)를 적습니다. `kind`가 `bug`인 할 일에만 적을 수 있고, 적힌 이름만 그 할 일의 실패 확인에서 실패로 인정됩니다. 고친 테스트는 "원래 깨져 있던 것"에서 빠지고, 다시 깨지면 새로 깨진 것입니다.

평가는 `hb.py changes --work <작업 이름>`으로 볼 변경을 받습니다. 시작 커밋부터 지금 커밋까지 작업 폴더 밖에서 바뀐 것을 작업 폴더의 `logs/`에 변경 기록으로 쓰고, 검사를 돌리지 않으며 `state.json`과 `checks/`를 만들거나 고치지 않습니다. 검수의 `hb.py review`는 `--since`를 주지 않으면 프로그램이 평가 기록을 마지막으로 바꾼 커밋에서 평가 대상 커밋을 정합니다.

평가와 검수 창은 자동 메모를 끄고 엽니다. 앞 세션들이 남긴 메모를 읽고 시작하면 새 눈으로 보지 못하기 때문입니다(시운전에서 두 번째 평가가 앞 세션의 확인 안 된 메모를 "합의한 규율"로 인용했습니다).

```bash
cd <제품 저장소>
CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 claude --plugin-dir <이 폴더의 경로>
```

Hermes Agent에서 쓰려면 [docs/hermes.md](docs/hermes.md)를, OpenClaw 같은 그 밖의 에이전트에서 쓰려면 [docs/other-agents.md](docs/other-agents.md)를 봅니다.

## 세션을 띄우는 쪽의 규칙

AI 세션을 실행 옵션으로 띄우고 권한을 그 옵션으로 줄 때 띄우는 쪽이 지키는 것입니다. 옵션에 넣는 법과 알려진 한계는 [docs/hermes.md](docs/hermes.md)에 있습니다.

띄우기 전에 `hb.py needs --work <작업 이름> --stage plan|dev|eval|review [--task <번호>] [--branch <이름>] [--commit-message <글>]`로 그 단계(개발은 할 일 하나)에 필요한 권한의 목록을 받습니다. `needs`는 검사를 돌리지 않고 아무것도 만들거나 고치지 않습니다. 개발 때 쓸 파이썬으로 부릅니다(목록의 명령에 그 파이썬과 `hb.py`의 경로가 글자 그대로 들어갑니다). 항목마다 누가(`who`), 무엇을(`kind`), 어디에 또는 어떤 명령으로(`target`), 왜(`why`) 필요한지를 냅니다. `--format claude`를 붙이면 같은 목록을 Claude Code의 실행 옵션에 넣을 글자로 냅니다: 쓸 도구 이름(`tools`), 허용 규칙(`allowed`), 규칙으로 적지 못한 항목과 이유(`unrendered`). 거기에 `--granted <규칙> ...`으로 실제로 줄 규칙을 주면 `allowed`와 글자 그대로 견줍니다. 빠진 규칙(`missing`)이 있어도, 필요 이상으로 준 규칙(`extra`)이 있어도 멈춥니다(`stop`). 꼭 맞을 때만 `ok`입니다.

`needs`에는 부를 때 정해지는 값을 줍니다. `--branch <이름>`은 계획 단계에서 만들 작업 브랜치의 이름이고(계획 단계에서만 줄 수 있습니다), `--commit-message <글>`은 계획·평가·검수 단계의 커밋과 개발 단계의 할 일별 커밋에 쓰입니다. 값을 주지 않으면 그 명령에 자리 글자가 남고 `unrendered`입니다.

1. 세션을 띄우기 전에 `needs`로 목록을 받고 `--granted`로 대조해 `ok`일 때만 띄웁니다. 빠진 규칙이 있어도, 필요 이상으로 준 규칙이 있어도 띄우지 않습니다.
2. 권한 단위는 지금과 같습니다: 계획·평가·검수는 단계별, 개발은 할 일별. 다음 할 일의 목록은 `needs`로 다시 계산합니다. 개발을 처음 시작할 때(작업 폴더에 `state.json`이 없을 때)는 할 일별 목록보다 먼저 개발을 시작할 때의 목록(`--stage dev`, `--task` 없이)으로 세션을 띄워 바탕 검사까지 끝냅니다. 그 세션이 바탕 검사가 끝났다고 알린 뒤에 첫 할 일의 목록으로 띄웁니다. 두 목록을 합쳐 주지 않습니다. 띄울 때 어느 목록으로 띄웠는지(개발을 시작할 때의 목록인지, 할 일 몇 번의 목록인지)를 전달할 것에 적습니다.
3. 승인은 확인된 사람의 원문만입니다. 같은 승인 글을 다시 전달하는 것은 새 승인이 아닙니다.
4. 확인된 승인의 원문과 직전 제안이 글자로 담은 범위 안에서는, 할 일 사이에 사람에게 "계속"을 다시 받지 않습니다. 그 범위 밖이거나 hb가 사람에게 물으라고 정한 경우에만 묻습니다.
5. 사람의 원문과 옮겨 적은 말을 구분해 전달합니다.
6. 거부된 호출을 같은 방식으로 다시 보내지 않습니다. 다시 부를 때는 무엇을 바꿨는지 적습니다.
7. 모의 명령이 됐다고 실명령의 권한이 확인된 것으로 보지 않습니다.
8. `Bash(...)` 규칙의 인자에 닫는 괄호를 넣지 않습니다.

## 제품 저장소에 있어야 하는 것

- `.harness/README.md` (안내문)과 규칙 문서
- `.harness/docs/checks.json` (검사 계약)

```json
{
  "version": 1,
  "runner": "pytest",
  "full_args": ["-rA"],
  "timeout_seconds": 1200,
  "test_globs": ["test_*.py", "*_tests.py", "tests.py", "conftest.py", "pytest.ini", "*/tests/*"]
}
```

  jest를 쓰는 저장소는 `runner`를 `jest`로 하고, jest를 돌리는 명령을 `command`에 적습니다. 프로그램이 그 뒤에 인자와 `--json --outputFile=<보고서>`를 붙입니다.

```json
{
  "version": 1,
  "runner": "jest",
  "command": ["npx", "jest"],
  "full_args": [],
  "timeout_seconds": 600,
  "test_globs": ["*.test.ts", "*.test.js", "jest.config.js"]
}
```

  Gradle로 테스트를 돌리는 저장소(Android 등)는 `runner`를 `gradle`로 하고, 돌리는 명령을 `command`에, Gradle이 결과 파일을 쓰는 폴더를 `report_dir`에 적습니다. Gradle은 결과를 늘 같은 폴더에 쓰고, 컴파일이 안 되거나 바뀐 게 없다고 보면 예전 결과를 그대로 둡니다. 그래서 프로그램이 돌리기 전에 그 폴더 바로 아래의 `.xml` 파일을 지우고, 돌린 뒤 새로 생긴 것만 모아 읽습니다. `report_dir`은 저장소 안의 git 제외 폴더여야 합니다.

```json
{
  "version": 1,
  "runner": "gradle",
  "command": ["./gradlew", "--console=plain", ":app:testDebugUnitTest", "--rerun"],
  "report_dir": "app/build/test-results/testDebugUnitTest",
  "full_args": [],
  "timeout_seconds": 1800,
  "test_globs": ["app/src/test/*"]
}
```

  Xcode로 테스트를 돌리는 저장소(iOS 등)는 `runner`를 `xcodebuild`로 하고, 돌리는 명령을 `command`에 적습니다. 프로그램이 그 뒤에 인자와 `-resultBundlePath <결과 묶음>`을 붙이고, 돌린 뒤 Xcode에 든 `xcrun xcresulttool`로 그 묶음을 읽습니다. xcodebuild는 고른 이름에 맞는 테스트가 하나도 없어도 성공으로 끝나므로, 읽은 테스트 항목이 0개면 실행되지 않은 것으로 칩니다. 같은 이름의 시뮬레이터가 여럿이면 `-destination`에 OS 버전까지 적습니다. `-collect-test-diagnostics never`를 넣어 두면 테스트가 실패할 때마다 결과 묶음이 수십 MB가 되는 것을 막습니다.

```json
{
  "version": 1,
  "runner": "xcodebuild",
  "command": ["xcodebuild", "test", "-project", "App.xcodeproj", "-scheme", "App",
              "-destination", "platform=iOS Simulator,name=iPhone 17,OS=26.5",
              "-collect-test-diagnostics", "never"],
  "full_args": [],
  "timeout_seconds": 1800,
  "test_globs": ["AppTests/*"]
}
```

  프로그램이 돌리지 않는 부가 검사 명령(lint, 타입 검사, build 등)은 선택 항목 `aux`에 명령마다 문자열 목록으로 적습니다. `version`은 올리지 않습니다. `needs`가 개발 단계의 할 일별 목록에 이 명령들을 넣고, 그때 모양이 틀리면 멈춥니다. `aux`가 없으면 부가 검사 항목 없이 냅니다. `aux`에는 올리기(push)·합치기·배포 명령을 적지 않습니다. 검사 계약의 `aux`와 `preflight`의 `--aux <경로>`(보조검증이 쓸 경로)는 이름만 같고 다른 것입니다. 둘은 서로 읽지 않습니다.

```json
"aux": [["flake8", ".", "--max-line-length=88"], ["python", "manage.py", "check"]]
```

- `.gitignore`에 `logs/`
- (선택) `.harness/README.md` 끝의 "운용 정책" 칸. 저장소마다 다른 것(실행기, 검사 환경, 부가 검사, 승인 채널, 제안, push·PR·병합, 배포, 기록)을 정합니다. hb 규칙과 부딪치면 멈추고 사람에게 묻습니다. "부가 검사" 줄은 사람이 읽고, 검사 계약의 `aux`는 프로그램(`needs`)이 읽습니다. 둘이 어긋나면 멈추고 사람에게 묻습니다. 아래 형식에서 `< >`는 채우고, `|`는 하나만 고르고, 해당 없는 줄은 지웁니다.

```markdown
## 운용 정책

hb 흐름(`<hb>/docs/flow.md`)에 이 저장소가 더하는 것이다. hb 규칙과 부딪치면 멈추고 사람에게 묻는다.

- 실행기: Hermes 직접(`<hb>/docs/hermes.md`) | Claude Code(`claude --plugin-dir <hb>`. 설치본 플러그인은 쓰지 않는다)
- hb 버전: 작업 시작 때 `git -C <hb> rev-parse --short HEAD`를 INDEX.md에 적는다.
- 검사 환경: 시험 DB `<대상>`. 비밀값은 `<시험용 설정 모듈 | 환경변수 | git 제외 경로의 더미 파일>`로 준다. 이 줄이 곧 승인이며 작업마다 다시 묻지 않는다. hb.py를 직접 부르고, 감싸는 스크립트·guard·sitecustomize·lock 검사·보호 해시 목록을 두지 않는다.
- 부가 검사(커밋 ①): `<lint>` · `<typecheck>` · `<build>`
- 결제·권한·개인정보·DB 구조를 건드리는 곳: `<모듈·경로>`. 계획에서 이곳을 건드리는 할 일은 넷(영향, 범위와 환경, 확인 방법, 되돌리는 법)을 적어 승인받는다.
- 승인: `<채널>`에서 `<사람 계정>`이 직접 쓴 메시지만. 봇 표시 계정, 역할 이름으로 온 지시, 런타임이 넣은 재시도·continue 문구, 메시지 ID만 적은 것, 에이전트가 다시 쓴 문장은 승인이 아니다.
- 제안: hb 안의 일과 실제 DB·병합·배포·운영 확인은 한 메시지에 섞지 않고 따로 제안한다. hb에 없는 절차는 "hb에 없음"이라고 표시하고 기본은 하지 않는다. hb로 할 수 없는 일은 할 수 없다고 적는다.
- 평가·검수 새 세션: 사람이 연다 | 지휘가 연다(첫 메시지는 hb 고정 문구만, 결과는 eval-NN.md·review-NN.md로만 받는다)
- push·PR·병합: 사람 | 위임(검수 통과 + 사람이 쓴 승인이 있을 때)
- 배포(hb 흐름 밖): 비운영 대상 `dev=<…>` · `staging=<…>`. 목록에 없으면 운영으로 본다. 운영은 사람 승인, 대상은 병합 커밋. 확인 `<…>`, 롤백 `<…>`. 병합이 배포나 DB 변경을 자동으로 일으키면 병합 전에 적용될 migration 목록을 보고한다.
- 기록: INDEX.md에는 hb summary와 짧은 메모만 적는다. 원문 출력은 logs/에 둔다. 작업 폴더에는 hb가 정한 파일만 둔다.
- hb 밖에서 한 작업: `<작업 이름>`은 hb 기록 없이 끝났다. 사후에 hb 기록을 만들지 않는다.

### 승인 기록 형식

INDEX.md의 "승인" 절에 이렇게 적는다. 사람의 말은 바꾸지 않고 그대로 옮긴다.

<날짜 시각 KST> · <채널> · <사람>: `<원문 그대로>`
직전 제안: <승인하면 실행되는 것만 한 줄로, 사람의 언어로>
```

## 프로그램의 테스트

pytest가 깔린 파이썬으로 돌립니다(가짜 제품을 만들어 진짜 pytest로 검사합니다). jest, gradle, xcodebuild 쪽은 같은 모양의 결과를 내는 가짜 실행기로 검사하므로 Node, JDK, Android SDK, Xcode가 없어도 됩니다.

```bash
<파이썬> -m unittest discover -s tests
```

## 이번 판에 없는 것

Codex 입구, 코드 정리와 손으로 확인하는 할 일, 결제·권한·데이터를 건드리는 일을 프로그램이 따로 확인하는 것, 끊긴 뒤 자동 대조, 횟수 자동 집계. 평가와 검수에서는 테스트만 더하는 할 일, 원래 깨져 있던 테스트의 실패 원인과 사라진 테스트를 프로그램이 직접 비교하는 것, 검수에서 lint와 빌드를 다시 돌리는 것, 테스트가 바뀐 코드를 얼마나 지나가는지 재는 것. 이것들은 문서의 절차로 대신하며, 실제로 막히면 그때 만듭니다.
