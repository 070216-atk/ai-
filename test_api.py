import requests, json

BASE = 'http://localhost:8000'

print('=== health ===')
print(requests.get(f'{BASE}/api/health').json())

print('\n=== /api/sessions ===')
print(json.dumps(requests.get(f'{BASE}/api/sessions').json(), indent=2, ensure_ascii=False))

print('\n=== /api/start ===')
r = requests.post(f'{BASE}/api/start', json={'question': '求极限 lim(x->0) sin(x)/x', 'answer': '用洛必达法则'})
print(f'status: {r.status_code}')
if r.status_code == 200:
    sid = r.json()['session_id']
    print(f'session_id: {sid}')
    print(f'first_probe: {r.json().get("first_probe", "")[:80]}')

    print('\n=== /api/probe (答"不知道") ===')
    r2 = requests.post(f'{BASE}/api/probe', json={'session_id': sid, 'user_response': '我不知道'})
    print(f'status: {r2.status_code}')
    if r2.status_code == 200:
        d = r2.json()
        print(f'should_end: {d.get("should_end")}')
        print(f'ai_probe: {d.get("ai_probe", "")[:100]}')
        print(f'probe_level: {d.get("probe_level")}')
        print(f'quality: {d.get("quality")}')
    else:
        print(r2.text)
else:
    print(r.text)

print('\n=== 试恢复 ===')
sessions = requests.get(f'{BASE}/api/sessions').json()
if sessions:
    sid2 = sessions[0]['session_id']
    r3 = requests.get(f'{BASE}/api/session/{sid2}/resume')
    print(f'resume status: {r3.status_code}, rounds: {len(r3.json().get("rounds", []))}')
