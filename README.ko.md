# ilji (일지)

Claude Code 대화 기록과 git으로 그날의 작업 일지를 쓰고, 파일과 커밋을 디스크와 대조하는 명령줄 도구입니다. 모델도 네트워크도 쓰지 않습니다.

에이전트와 종일 일하면 저녁에 무엇을 했는지 말하기 어렵습니다. 에이전트에게 일지를 맡기면 자기가 했다고 말한 내용을 되풀이합니다. ilji는 기록에서 부탁한 일과 파일을 뽑은 다음, 그 파일이 지금 같은 내용으로 있는지 직접 봅니다.

[English](https://github.com/hyeonjoong/ilji/blob/main/README.md) | [기획서](https://github.com/hyeonjoong/ilji/blob/main/docs/planning.ko.md)

```text
만들거나 고친 파일 (3):

- 만듦 `retry.py`: 있음, 그 뒤 바뀜, 커밋 안 됨
- 만듦 `test_retry.py`: 있음, 내용 같음
- 만듦 `notes.md`: 없음, 같은 내용이 `docs/backoff.md`에 있음
```

위는 `python examples/demo.py ko`가 지어낸 하루로 만든 결과의 일부입니다.

## 시작

```bash
pip install git+https://github.com/hyeonjoong/ilji
```

```bash
ilji today --lang ko
ilji 2026-03-01 --lang ko
ilji week --lang ko
ilji yesterday --lang ko --append ~/diary.md
```

- `--append`는 그날 일지를 한 번만 넣습니다. 이미 있으면 아무것도 하지 않습니다. 원래 글은 고치지 않고, 넣기 전 파일을 `diary.md.before-ilji`로 남깁니다.
- 넣은 일지는 나중에 갱신하지 않으므로 `today`보다 `yesterday`를 권합니다.
- `--exclude 이름이나경로`로 프로젝트를 시간까지 뺍니다.
- `ilji schedule --append ~/diary.md`는 매일 00:10에 전날 일지를 쓰는 cron 줄을 보여 줍니다. `--launchd`를 붙이면 macOS용 파일을 보여 줍니다. 설치는 직접 합니다.

## 일지에 적히는 것

- 부탁한 일: 사람이 쓴 말의 앞부분. 바꿔 쓰지 않고 길이만 줄이며, 문장부호는 키보드 문자로 바꿉니다.
- 파일: 그대로 있는지, 바뀌었는지, 없어졌는지, 다른 이름으로 옮겼는지. 기록에 전체 내용이 없으면 마지막 수정이나 파일 시각만 보며, 그렇게 판단한 파일은 따로 세고 그렇다고 적습니다.
- 커밋: 브랜치에 있는지, 고쳐 써서 버려졌는지, 아예 없는지, 푸시했는지
- PR과 릴리스: 기록에 나온 주소. 온라인 확인은 하지 않습니다.
- 끝나지 않은 일, 그리고 끝난 일마다 다음에 다시 쓸 요청문
- 시간: 추정값입니다. 10분 넘게 쉰 시간은 빼고, 동시에 돌아간 세션은 한 번만 셉니다.

## 한계

- 파일이 같은 내용으로 있는지는 알지만 내용이 맞는지는 모릅니다.
- "그 뒤 바뀜"은 누가 바꿨는지 말해 주지 않습니다.
- 에이전트가 일하는 동안 읽은 시간과 자리를 떠나 생각한 시간은 사람의 시간으로 잡히지 않습니다.
- Claude Code는 기본 설정에서 30일이 지난 기록을 지우므로 그 전 날짜는 쓸 수 없습니다.
- 기록에 없는 커밋은 저장소에 설정된 `user.email`과 주소가 같을 때만 적습니다.
- 비밀값은 흔한 모양만 가립니다. 나누기 전에 읽어 보세요.

MIT 라이선스
