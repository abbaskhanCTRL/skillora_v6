import asyncio
from sqlalchemy import text
from app.core.database import AsyncSessionLocal

async def check():
    async with AsyncSessionLocal() as session:
        tenants = await session.execute(text('SELECT id, name FROM tenants'))
        all_t = tenants.fetchall()
        print('TENANTS count:', len(all_t))
        for t in all_t:
            tid = str(t[0])
            await session.execute(text("SELECT set_config('app.current_tenant', :tid, false)"), {'tid': tid})
            users = await session.execute(text('SELECT id, tenant_id, role, created_at FROM users'))
            u_rows = users.fetchall()
            if u_rows:
                print(f'Tenant {tid} ({t[1]}):')
                for u in u_rows:
                    print(f'  User: {u}')
                resumes = await session.execute(text('SELECT id, user_id, filename, created_at FROM resumes'))
                for r in resumes.fetchall():
                    print(f'  Resume: {r}')
                analyses = await session.execute(text('SELECT id, user_id, readiness_raw, created_at FROM analyses'))
                for a in analyses.fetchall():
                    print(f'  Analysis: {a}')
            cs_rows = await session.execute(text('SELECT skill_name, canonical_id, section, sentence_text FROM candidate_skills LIMIT 20'))
            for row in cs_rows.fetchall():
                print(f'    Skill: {row}')
                sg = await session.execute(text('SELECT count(id) FROM skill_gaps'))
                print(f'  Skill gaps count: {sg.scalar()}')
                rm = await session.execute(text('SELECT count(id) FROM roadmap_items'))
                print(f'  Roadmap items count: {rm.scalar()}')

if __name__ == '__main__':
    asyncio.run(check())
