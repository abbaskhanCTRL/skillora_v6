import asyncio
import httpx
from app.core.security import create_access_token
from app.core.database import AsyncSessionLocal
from sqlalchemy import text

async def test():
    async with AsyncSessionLocal() as session:
        tid = '62385705-7c80-4fe3-b741-9f64d2673cc2'
        await session.execute(text("SELECT set_config('app.current_tenant', :tid, false)"), {'tid': tid})
        res = await session.execute(text("SELECT id, tenant_id FROM users WHERE tenant_id = :tid"), {'tid': tid})
        user = res.fetchone()
        print('User:', user)
        token = create_access_token(data={'sub': str(user[0]), 'tenant_id': str(user[1]), 'role': 'candidate'})
        
        async with httpx.AsyncClient(base_url='http://127.0.0.1:8000/api/v1') as client:
            headers = {'Authorization': f'Bearer {token}'}
            r_dash = await client.get('/dashboard', headers=headers)
            print('\n/dashboard status:', r_dash.status_code)
            dash_data = r_dash.json()
            print('overall_readiness:', dash_data.get('overall_readiness'))
            print('dimensions:', dash_data.get('dimensions'))
            print('jobs count:', len(dash_data.get('jobs', [])))
            print('gaps count:', len(dash_data.get('skills', [])))

            r_res = await client.get('/resumes', headers=headers)
            print('\n/resumes status:', r_res.status_code)
            res_data = r_res.json()
            print('resumes count:', len(res_data))
            if res_data:
                print('resume skills count:', res_data[0].get('skill_count'))
                print('first 3 skills:', res_data[0].get('skills', [])[:3])

            r_gaps = await client.get('/gaps', headers=headers)
            print('\n/gaps status:', r_gaps.status_code)
            print('gaps count:', len(r_gaps.json()))

            r_road = await client.get('/roadmaps', headers=headers)
            print('\n/roadmaps status:', r_road.status_code)
            print('roadmaps count:', len(r_road.json()))

if __name__ == '__main__':
    asyncio.run(test())

