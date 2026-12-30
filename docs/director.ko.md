# 한 숏의 제작 판단을 다시 따라가기

이 가이드는 작업자가 레퍼런스를 고른 이유에서 출발해 다음 수정의 범위를 정하는 과정을 다룬다. 재생 예제에는 가상의 인물과 좌표만 넣었다. 원본 대화, 영상, 장면 파일과 계정 정보는 프로젝트 로컬에 둔다.

## 먼저 실행하기

Python 3.10 이상이 있는 저장소 루트에서 실행한다. Windows에서는 설치된 환경에 따라 `python` 대신 `py -3`를 쓴다.

```sh
python tools/replay_demo.py
python vfx.py crew blender review --specialist human_motion --specialist decision --state examples/replay/receive/film_state.json
python vfx.py review inspect examples/replay/turn/film_state.json examples/replay/turn/observations.json
```

첫 명령은 임시 폴더에 입력만 복사한다. 예측을 기록한 뒤 모의 답변을 복사해 비교하고 임시 폴더를 정리한다. 나머지 두 명령은 읽기 전용이다. 결과의 `read`는 담당자가 읽을 파일, `return_fields`는 인계할 내용이다.

| 합성 숏 | 관측과 판단 | 모의 피드백을 대조하면 |
| --- | --- | --- |
| [회전](../examples/replay/turn/observations.json) | 왼발이 고정돼야 하는 구간의 기준점이 2.1 mm 이동한다. 오른발이 11프레임에 들리고 왼발은 12프레임에 안정된다. | 모의 검토자는 카메라를 유지하고 지지 전환 순서와 발 밀림을 고치라고 했다. 두 항목이 일치한다. |
| [레버 받기](../examples/replay/receive/observations.json) | 손이 먼저 올라가고 오른 손목의 방향 변화가 기준을 넘는다. 전완 방향을 이전 프레임으로 고정해도 각도가 크다. | 모의 검토자는 손목과 시선을 모두 지적한다. 시선은 입력에 없어 `missed`에 남는다. |

이 예제는 오류와 누락이 드러나는지 검사한다. 실제 사용자의 취향 예측 정확도를 추정하려면 당사자의 시간순 미공개 답변이 필요하다.

## 누가 무엇을 넘기는가

| 단계 | 담당 에이전트 | 전달할 근거 |
| --- | --- | --- |
| plan | `vfx_director` | 현재 지시, 납품 범위, 버전별 유지 사항, 반드시 선행할 사건 |
| reference | `vfx_researcher` | 직접 받은 자료와 검색 자료의 구분, 검색어와 도구, 열어 본 시점, 채택·제외 이유 |
| image · storyboard · prompt | `vfx_designer` | 채택된 이미지 순서, 인물·크기·구도, 프롬프트의 변경 부분 |
| previs · build | `vfx_motion` | 변경한 컨트롤, 장면 버전, 입력과 실제 실행 결과, 재측정 구간 |
| generate | `vfx_producer` | 요청 버전과 계정 범위, 견적, 승인 근거, 실제 시도와 미해결 상태 |
| review | `vfx_reviewer` | 배우별 프레임, 관찰 사실, 가림·예외, 원인 후보와 반례, 유지할 요소 |
| feedback | `vfx_editor` | 예측과 실제 지시의 차이, 바꿀 부분, 재검사할 항목 |
| render · deliver | `vfx_delivery` | 납품 후보 해시, 해상도·길이·오디오, 연기·물리·기술 검수의 독립 결과 |

[스킬 경로](../config/workflow.json)는 백엔드와 단계에 따라 달라진다. [담당 역할](../config/crew.json)을 바꾼 뒤 `python tools/sync_agents.py`와 `python vfx.py skills validate`를 실행한다. [Codex 프로젝트 에이전트](https://developers.openai.com/codex/subagents/) 파일은 [이 폴더](../.codex/agents)에 있다. 저장소에서 작업할 때는 `read` 경로로 직접 읽을 수 있다. 기존 전역 스킬을 교체할 필요가 없다.

에이전트 위임이 허용되면 상위 에이전트가 해당 역할 하나에 현재 단계의 자료만 전달한다. 직접 수행하는 경우에도 같은 인계 형식을 쓴다. `crew`는 파일과 지시를 출력한다. 모델 실행, 병렬 작업, 결제, 업로드, 렌더는 시작하지 않는다. 상태 기록은 상위 담당자 한 명이 갱신한다.

### 실제 요청에 적용하기

- **이미지에서 시작** — `crew higgsfield reference`로 원본 구도와 가져올 요소를 구분한다. `image`에서 확정된 소스의 순서를 유지한다. 색만 바꾸는 지시라면 조명이나 인물 크기를 함께 바꾸지 않는다. `prompt`와 `generate`에서 입력 버전과 기존 시도를 확인한다. Blender 경로를 강제하지 않는다.
- **접시 합성** — 한 접시 영상을 먼저 확인한다. 각 소스의 배경을 제거하고 가장자리·그림자를 본다. 같은 소스의 검증된 컷아웃을 재사용해 네 자리로 배치하고 선택한 배경에 합성한다. [제작 순서와 승인 범위](../skills/miniature-film-director/references/collaborative-production-loop.md)를 따른다.
- **동작 수정** — `crew blender review --specialist human_motion --specialist decision`으로 문제의 시작 직전과 결과 직후를 포함한다. 연기가 문제면 `--specialist acting`, 재료 변형이 핵심이면 `--specialist food`를 추가한다. 형상, 관절, 화면상의 위치를 구분한다. 같은 보정이 반복되면 가장 최근에 정상인 버전과 한 요인씩 비교한다.

## 레퍼런스와 도구의 사용 이력

[관측 예시](../examples/replay/receive/observations.json)에서 `references`는 순서가 있는 목록이다. 받은 자료는 `supplied`, 내부 자료는 `local`, 찾아낸 자료는 `search`로 표시한다. 검색했다면 `tool`과 `query`를 함께 남긴다. 출처와 읽은 위치에 관찰한 특성, 채택 여부와 적용 이유를 연결한다. 볼 수 없었던 자료는 `unavailable`로 둔다. 검색 결과 제목으로 본문을 추정하지 않는다.

`tools`에는 실제 사용 순서대로 도구·방법·상태·결과를 남긴다. 실패한 실행을 성공 근거로 쓰지 않는다. 선택한 방법과 결과물의 차이를 비교할 때 입력 순서, 프롬프트 버전, 장면 버전과 관련 설정을 함께 보존한다. 자격 증명이나 서명된 링크를 붙여 넣지 않는다.

## 실제 Blender 장면에서 측정하기

[마커 설정 예시](../examples/markers.json)를 로컬에 복사한다. 신뢰하는 장면의 평가된 오브젝트 원점이나 본에 부착한 Empty의 이름을 지정한다. 두 발이나 양손은 각기 다른 `site`로 추가한다. 아래 명령은 별도 백그라운드 프로세스에서 저장한 장면을 열고 새 JSON 한 개를 쓴다.

```sh
blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python tools/sample_motion.py -- .local/scene.blend .local/markers.json .local/observations.json
```

- `range`는 양 끝을 포함한다. `mm_per_unit`은 장면 단위당 실제 mm 값이다. `exclude`에 가리거나 식별할 수 없는 프레임을 적는다. 샘플러의 visible은 분석에 사용할 수 있다는 사용자 표시다. 화면 가시성을 자동 판정하지 않는다.
- 발은 고정된 물질점과 단위 스케일의 강체 지지대 마커를 쓴다. `planted_range`는 기대하는 지지 구간이다. 접지 구간 첫 위치 대비 변위를 mm로 측정한다. 발끝 회전이나 움직이는 지지대를 발 미끄러짐으로 오인하지 않게 기준점을 확인한다.
- 손목은 월드 좌표에서 팔꿈치→손목과 손목→손바닥 두 방향 사이의 각도를 도 단위로 잰다. 일직선이면 0°이다. `hold_forearm_deg`와 `hold_palm_deg`는 각각 이전 프레임의 한 방향을 유지했을 때의 값이다. 신체의 보편적 한계각이나 리그 오류를 확정하는 수치로 사용하지 않는다.
- `order`는 작업자가 관찰한 두 시점의 엄격한 선후관계를 검사한다. 동시 동작이면 이 규칙을 쓰지 않는다. 관측 공백, 2D 투영, 길이가 0인 벡터는 별도 표시한다. 실제 접촉 표면, 힘, 무게중심, 의도는 따로 확인한다.
- 저장 장면의 바이트 해시만 확인한다. 외부 참조·시뮬레이션 캐시·드라이버 의존성은 별도 버전으로 기록한다. 자동 실행 비활성화로 평가가 달라지는 장면은 먼저 독립 검증한다. 렌더 결과는 별도의 대상 버전이다.

## 동작 수정 전후 비교

수정한 동작이 관객에게 보이는지 확인할 때는 **본편에서 발견하고, 같은 순간의 다른 각도에서 원인을 찾은 뒤, 본편으로 돌아온다.** 아래는 가상의 택배원이 열쇠를 건네는 장면이다.

| 확인 순서 | 실제로 볼 것 | 인계할 내용 |
| --- | --- | --- |
| 관객 시점 1배속 | 설명을 읽기 전에 보이는 행동을 적는다. 상대가 열쇠를 볼 시간과 손을 내미는 순서를 본다. | 행동을 알아본 첫 프레임과 마지막 프레임, 의미가 달라지는 지점 |
| 정면과 측면 | 정면에서 소매와 손의 겹침을 본다. 몸이 작아 보이면 측면에서 발, 골반, 몸통의 기울기를 확인하고 기준 모델의 앞·뒤·옆 비율과 대조한다. | 숨겨진 부분, 측정한 접촉과 추정한 원인을 구분한다. |
| 전후 비교 | 같은 인물, 프레임, 카메라와 고정 배율을 유지한다. 한쪽 화면만 손을 따라 확대하면 미끄러짐이 가려진다. | 유지할 동작과 고칠 동작을 구분한다. 타이밍을 바꿨다면 같은 시각과 같은 사건을 따로 맞춰 본다. |
| 본편 재확인 | 앞뒤 컷을 이어 보며 시선, 발 디딤, 소품 위치와 빛의 변화를 살핀다. | 단독 테스트의 결과와 본편 반영 여부를 따로 적는다. 본편을 못 봤다면 해당 판단은 미확인으로 남긴다. |

**수정 요청 예시**　“발을 딛고 멈추는 타이밍은 유지한다. 열쇠를 건넬 때 손을 바깥으로 돌려 관객 화면에서 열쇠 끝이 소매 밖으로 보이게 한다. 상대가 열쇠를 보고 손을 뻗을 때까지 그 자세를 유지한다.”

- **보행**　이동할 곳을 보는 순간부터 방향 전환, 첫발, 정지 후 다음 일까지 잇는다. 긴 옷은 앞자락과 신발에서 발의 교대가 읽히는지 확인한다. 힘을 쓸 때 벌린 발이나 의도한 옆걸음은 보존한다.
- **시선과 대기**　먼저 도착해 기다려야 한다면 무엇을 지켜보는지 명시한다. 다음 동작이 뒤늦게 빨라지면 도착 시점과 상대의 신호를 먼저 비교한다.
- **참고 동작**　원본의 구간과 가져올 동작 원리를 적고 새 인물의 체형, 의상과 도구 위치에 맞춰 다시 확인한다. 기준 T포즈는 형태 비교에 쓴다.

### 로컬 영상 두 편을 나란히 보기

FFmpeg와 ffprobe가 설치돼 있고 libx264를 쓸 수 있을 때 저장소 루트에서 실행한다. 아래 예제의 두 파일은 각각 본편 F101과 F109에서 시작한다. 각 영상에서 F113부터 F142까지 30쌍을 뽑는다. 왼쪽이 수정 전이고 오른쪽이 수정 후다.

```sh
python skills/animation-causality-review/scripts/compare_motion.py before.mp4 after.mp4 pair.mp4 --before-first 101 --after-first 109 --start 113 --end 142
```

- 시작 번호를 생략하면 각 파일의 첫 화면이 F1이다. `--quarter`를 붙이면 같은 프레임을 ¼배속으로 보여 준다. `--crop 240 120 480 360`은 양쪽 모두 왼쪽 240, 위 120픽셀에서 시작해 가로 480, 세로 360픽셀을 잘라낸다.
- 영상 크기, 프레임률, 시간 간격과 구간 길이를 검사한다. 실제 카메라와 촬영 배율, 입력한 시작 번호가 맞는지는 작업자가 확인한다. 결과는 무음 검수본이며 기존 출력을 덮어쓰지 않는다.
- [검수 기준과 수정 요청 방식](../skills/animation-causality-review/references/matched-motion-review.md) · [비교 도구](../skills/animation-causality-review/scripts/compare_motion.py)

## 기존 film_state.json에 기록하기

[기본 상태](../skills/miniature-film-director/assets/film-state.template.json)에 현재 후보 ID를 지정한다. `artifacts`의 같은 ID에 상태 파일 기준 경로와 SHA-256을 기록한다. 측정 JSON의 `target`과 `sha256`이 일치해야 한다. [최소 예시](../examples/replay/turn/film_state.json)를 참고한다. 공용 예제를 수정하지 말고 개인 작업 폴더에서 실행한다.

```sh
python vfx.py review inspect .local/film_state.json .local/observations.json
python vfx.py review forecast .local/film_state.json .local/observations.json --revision 0
python vfx.py crew blender feedback --state .local/film_state.json
# 실제 피드백을 받은 뒤에만 실행
python vfx.py review feedback .local/film_state.json .local/reply.json --revision 1
python vfx.py review score .local/film_state.json
```

숫자는 읽은 상태의 `revision`을 사용한다. 기록 시마다 1씩 증가한다. 쓰기 충돌이 나면 최신 상태를 다시 읽는다. 잠금 파일이 남아 있으면 기존 작성자가 종료됐는지 확인한다. 단일 작업 폴더의 협력적 잠금이며 다른 장치 간 동시 편집을 통제하지 않는다.

1. `forecast`는 관측치와 규칙으로 수정·유지·추가 확인을 분류하고 `checks`에 고정한다. 범위가 제한된 검사다. 무결성 값은 우발적인 변경을 찾는다. 권한이나 검토 시점을 인증하지 않는다.
2. `feedback`은 [출처와 범위를 표시한 답변](../examples/replay/turn/reply.json)을 별도 `decisions`에 추가한다. 일부만 수정해도 `revise`로 기록하고 `keep`에 유지할 부분을 남긴다. 다음 담당자가 수정 범위를 정한다. 생성, 비용 지출, 최종 납품을 승인하지 않는다.
3. `score`는 응답이 확인된 사례만 비교한다. 행동 일치와 행동 및 배우·부위·쟁점 목록 일치를 따로 센다. 자유 서술의 의미나 수정 방법까지 일치하는지는 사람이 판단한다. 한번 측정한 후보의 비교는 1회다. 변경 시 새 ID와 새 바이트가 필요하다.
4. 예측 전에 이후 대화·수정본·답변이 들어간 자료를 제외한다. 파일의 자유 서술에 정답이 섞였는지 자동으로 보증할 수 없다. 이미 결론을 아는 이력은 사후 분석으로 표시한다. 샘플이 부족하면 판단을 보류한다.
