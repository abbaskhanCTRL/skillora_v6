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
        token = create_access_token(data={'sub': str(user[0]), 'tenant_id': str(user[1]), 'role': 'candidate'})
        
        async with httpx.AsyncClient(base_url='http://127.0.0.1:8000/api/v1') as client:
            headers = {'Authorization': f'Bearer {token}'}
            
            endpoints = [
                ('/dashboard', 'GET', None),
                ('/resumes', 'GET', None),
                ('/jobs', 'GET', None),
                ('/gaps', 'GET', None),
                ('/roadmaps', 'GET', None),
                ('/market', 'GET', None),
                ('/reports', 'GET', None),
                ('/skills', 'GET', None),
                ('/agents/run', 'POST', {}),
            ]
            
            for path, method, payload in endpoints:
                if method == 'GET':
                    resp = await client.get(path, headers=headers)
                else:
                    resp = await client.post(path, headers=headers, json=payload)
                print(f"{method} {path} -> {resp.status_code}")
                if resp.status_code >= 400:
                    print(f"   Error: {resp.text[:200]}")

if __name__ == '__main__':
    asyncio.run(test())

