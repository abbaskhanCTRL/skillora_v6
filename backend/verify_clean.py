import asyncio
import httpx
from app.core.security import create_access_token

async def test():
    token = create_access_token(data={'sub': 'e8bf5670-2b9d-4438-823a-b505f173372d', 'tenant_id': '62385705-7c80-4fe3-b741-9f64d2673cc2', 'role': 'candidate'})
    async with httpx.AsyncClient(base_url='http://127.0.0.1:8000/api/v1', timeout=15.0) as client:
        headers = {'Authorization': f'Bearer {token}'}
        r = await client.get('/resumes', headers=headers)
        print('Resumes count:', len(r.json()))
        skills = r.json()[0]['skills']
        print('Latest resume skills count:', len(skills))
        print('Sample skills from latest resume:')
        for s in skills[:6]:
            print(f"  {s['name']} -> Category: {s['category']}, Level: {s['level']}, Target: {s['required']}, Conf: {s['confidence']}, Evidence: {s['evidence'][:40]}")

        r_dash = await client.get('/dashboard', headers=headers)
        print('\nDashboard readiness:', r_dash.json().get('overall_readiness'))
        print('Jobs count in dashboard:', len(r_dash.json().get('jobs', [])))

if __name__ == '__main__':
    asyncio.run(test())

