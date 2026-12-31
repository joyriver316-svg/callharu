"""Apply CallGuard adaptations only to a private manager build, never to app sources."""
from pathlib import Path

root = Path(__file__).resolve().parents[2]
if root != Path.home()/'callharu-dev-db/manager/code' or (root/'.env').exists():
    raise RuntimeError('Expected private staging directory')


def change(file, old, new):
    data = file.read_text(encoding='utf8')
    if old in data and (old not in new or new not in data):
        file.write_text(data.replace(old,new),encoding='utf8')


for folder in ('admin','app','shared/auth','core'):
    for file in (root/folder).rglob('*.py'):
        change(file,'cg_policy_session','callharu_lab_staff')
        for port in ('8016','8017'):
            origin = f'"http://localhost:{port}"'
            change(file,origin,origin+',"http://127.0.0.1:8030"')

for file in (root/'admin/monitoring/parking_live.html',root/'admin/policies/policy_center.html'):
    change(file,'http://127.0.0.1:8016/?','/admin/local?')
    change(file,'http://127.0.0.1:8016/project','/project')
    change(file,'http://127.0.0.1:8017/admin','/admin/policies')
    change(file,'http://127.0.0.1:8017/#caseForm','/#caseForm')
change(root/'admin/policies/policy_center.html',"location.port==='8030'","false")
change(root/'admin/policies/policy_center.html',"location.port==='8031'?'/leads#settings'","true?'/leads#settings'")
change(root/'admin/policies/policy_center.html',"false?'/leads#settings'","true?'/leads#settings'")
# TX- and 29 hex digits fit the native form and validation limit of 32.
for file in (root/'admin/monitoring/cases.js',root/'admin/monitoring/compare_calls.html'):
    change(file,"'TX-'+uid()","'TX-'+uid().slice(0,29)")
