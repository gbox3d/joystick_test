# joystick_test

표준 USB 조이스틱과 Xbox 계열 게임패드 입력을 검증하기 위한 CLI 기반 테스트 도구입니다.

이 프로젝트는 사람이 수동으로 확인할 때도 쓸 수 있고, 나중에 AI 에이전트가 자동 검증할 때도 그대로 사용할 수 있도록 설계했습니다.

핵심 기능:

- 연결된 조이스틱 목록 조회
- 특정 장치 선택 후 일정 시간 입력 캡처
- 실시간 상태 출력
- JSONL 로그 파일 저장
- 최종 요약 JSON 저장
- 무입력 시 실패 처리 옵션
- 자동 종료

## 1. 대상 장치

현재 첨부된 Windows 게임 컨트롤러 화면 기준으로 확인된 장치 예시는 아래와 같습니다.

- 장치명: `Generic USB Joystick`
- 축: `X/Y`, `Z`, `Z Rotation`
- 버튼: `1..12`
- POV/Hat: 1개

이 도구는 특정 한 장치 전용이 아니라, `pygame`이 인식하는 표준 조이스틱/게임패드를 대상으로 동작합니다.

예:

- Generic USB Joystick
- Xbox 360 Controller
- Xbox One / Xbox Series Controller
- 기타 DirectInput / SDL 인식 장치

## 2. 설치

프로젝트 폴더:

```bash
cd d:\work\DugSimulator\joystick_test
```

의존성 설치:

```bash
uv sync
```

## 3. 빠른 시작

### 장치 목록 보기

```bash
uv run joystick-test --list
```

예상 출력:

```text
[0] Generic USB Joystick  axes=4 buttons=12 hats=1 guid=...
```

### 기본 테스트

기본값은 `10초`, `20Hz` 캡처 후 자동 종료입니다.

```bash
uv run joystick-test
```

### 특정 장치 인덱스 선택

```bash
uv run joystick-test --device-index 0
```

### 이름으로 장치 선택

```bash
uv run joystick-test --device-name "Generic USB"
```

## 4. 실시간 출력 형식

기본 출력은 사람이 보기 쉬운 한 줄 포맷입니다.

```text
t=  0.150s  axes[X=+0.0000 Y=-1.0000 Z=+0.0030 Rx=-0.0020] buttons[1,3] hats[hat0=(0, 1)]
```

의미:

- `axes[...]`: 각 축 값 `-1.0 .. +1.0`
- `buttons[...]`: 현재 눌린 버튼 번호
- `hats[...]`: POV/Hat 방향

축 이름은 일반적인 순서를 기준으로 표시합니다.

- `X`
- `Y`
- `Z`
- `Rx`
- `Ry`
- `Rz`
- `Slider0`
- `Slider1`

장치에 따라 실제 축 의미는 다를 수 있습니다.

## 5. 자동 검증용 기능

### 5.1 자동 종료

```bash
uv run joystick-test --duration 15
```

- `15초` 동안 캡처
- 시간이 지나면 자동 종료

무한 대기로 두고 싶으면:

```bash
uv run joystick-test --duration 0
```

### 5.2 로그 파일 저장

```bash
uv run joystick-test --log-file logs\session.jsonl
```

로그 파일은 JSONL 형식입니다.

구성:

- `session_start`
- `sample`
- `summary`

예:

```json
{"type":"sample","seq":3,"t_rel_s":0.151,"changed":true,"active":true,"axes":[0.0,-1.0,0.0,0.0],"buttons":[true,false,false],"buttons_pressed":[1],"hats":[[0,1]]}
```

### 5.3 최종 요약 저장

```bash
uv run joystick-test --summary-file logs\summary.json
```

요약에는 아래 정보가 포함됩니다.

- 장치명
- 축/버튼/Hat 개수
- 샘플 수
- 상태 변화 수
- 실제 입력 감지 여부
- 버튼별 press count
- Hat 변경 횟수
- 축별 최소/최대 범위
- 마지막 상태

### 5.4 무입력 실패 처리

AI 에이전트나 자동 검증에서 유용한 옵션입니다.

```bash
uv run joystick-test --duration 10 --fail-if-no-input
```

동작:

- 캡처 시간 동안 실제 입력이 한 번도 감지되지 않으면 종료 코드 `4`
- 입력이 있으면 종료 코드 `0`

## 6. AI 에이전트 권장 사용법

### 6.1 장치 검색

```bash
uv run joystick-test --list
```

### 6.2 10초 검증 실행

```bash
uv run joystick-test --device-name "Generic USB" --duration 10 --log-file logs\run.jsonl --summary-file logs\run-summary.json --fail-if-no-input
```

### 6.3 검증 포인트

AI 에이전트는 `summary.json`에서 최소한 아래 항목을 확인하면 됩니다.

- `device.name`
- `device.axes`
- `device.buttons`
- `device.hats`
- `results.input_detected`
- `results.button_press_counts`
- `results.axis_ranges`
- `results.hat_change_count`

권장 기준:

- 축이 움직였으면 해당 축의 `min/max` 범위가 `0` 근처를 벗어나는지 확인
- 버튼 검증 시 `button_press_counts`가 1 이상인지 확인
- POV 검증 시 `hat_change_count`가 증가했는지 확인

## 7. 주요 옵션

| 옵션 | 설명 |
|---|---|
| `--list` | 장치 목록 출력 후 종료 |
| `--device-index N` | 인덱스로 장치 선택 |
| `--device-name TEXT` | 이름 포함 문자열로 장치 선택 |
| `--duration SEC` | 캡처 시간, `0`이면 무한 |
| `--sample-rate HZ` | 샘플링 주기 |
| `--deadzone V` | 축 노이즈 제거용 deadzone |
| `--log-file PATH` | JSONL 로그 저장 |
| `--summary-file PATH` | 최종 요약 JSON 저장 |
| `--json` | 실시간 출력을 JSON으로 출력 |
| `--summary-json` | 종료 시 summary를 JSON으로 stdout 출력 |
| `--print-unchanged` | 상태 변화가 없어도 모든 샘플 출력 |
| `--fail-if-no-input` | 입력이 없으면 종료 코드 4 |

## 8. 권장 실행 예시

### 사람 확인용

```bash
uv run joystick-test --device-name "Generic USB" --duration 20
```

### 로그 포함 수동 검증

```bash
uv run joystick-test --device-name "Generic USB" --duration 20 --log-file logs\manual.jsonl --summary-file logs\manual-summary.json
```

### AI 자동 검증용

```bash
uv run joystick-test --device-name "Generic USB" --duration 10 --sample-rate 30 --log-file logs\agent.jsonl --summary-file logs\agent-summary.json --fail-if-no-input
```

### JSON stdout 중심 검증

```bash
uv run joystick-test --device-index 0 --duration 5 --json --summary-json
```

## 9. 종료 코드

| 코드 | 의미 |
|---|---|
| `0` | 정상 종료 |
| `2` | 장치를 찾지 못함 |
| `3` | 런타임 오류 |
| `4` | `--fail-if-no-input` 사용 시 입력 없음 |
| `130` | 사용자 중단 (`Ctrl+C`) |

## 10. 구현 메모

이 도구는 `pygame` 기반으로 구현되어 Windows 표준 게임 컨트롤러 입력을 읽습니다.

실제 동작 순서:

1. 조이스틱 장치 검색
2. 선택한 장치 열기
3. 일정 주기로 축/버튼/Hat 상태 읽기
4. 변화가 있으면 stdout 출력
5. JSONL 로그 기록
6. 종료 시 요약 생성

## 11. 파일 구성

```text
joystick_test/
├─ main.py
├─ pyproject.toml
└─ README.md
```

## 12. 참고

Windows 쪽 원본 상태 확인은 `joy.cpl`에서도 함께 할 수 있습니다.

권장 절차:

1. `joy.cpl`로 장치가 보이는지 확인
2. 본 CLI 도구로 동일 장치가 잡히는지 확인
3. 축/버튼/Hat이 기대대로 로그에 기록되는지 검증
