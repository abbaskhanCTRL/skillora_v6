import asyncio
import sys
from pathlib import Path
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.agents.state import AnalysisState
from app.agents.orchestrator import orchestrator

async def main():
    sample_resume = """
    JOHN DOE
    Senior Full Stack Engineer
    
    EXPERIENCE:
    Senior Software Engineer | Tech Corp (2021 - 2024)
    - Developed scalable microservices using Python, FastAPI, and Docker.
    - Designed PostgreSQL relational schemas and optimized complex SQL queries.
    - Deployed containerized applications to AWS with CI/CD automation.
    
    PROJECTS:
    - AI Search Platform: Built vector search pipeline with PostgreSQL pgvector and FastAPI.
    - Web Dashboard: Developed responsive user interface using TypeScript and React.
    
    SKILLS:
    Python, FastAPI, Docker, PostgreSQL, SQL, React, TypeScript, Git, Linux, Redis
    
    EDUCATION:
    B.S. in Computer Science (2017 - 2021)
    """

    state = AnalysisState(
        raw_resume_text=sample_resume,
        target_job_title="Senior Python Backend Developer",
        job_description="We are seeking a Senior Python Engineer skilled in Python, FastAPI, Docker, and PostgreSQL. Experience with AWS and Kubernetes is preferred."
    )

    print("Starting Multi-Agent Orchestration Pipeline...")
    final_state = await orchestrator.run_pipeline(state)

    print(f"Pipeline Terminal Status: {final_state.terminal_status}")
    print(f"Total Agent Events Emitted: {len(final_state.events)}")
    assert final_state.terminal_status == "complete"
    assert len(final_state.events) == 20  # 10 agents * 2 events (start + complete)

    print(f"Extracted Skills Count: {len(final_state.extracted_skills)}")
    assert len(final_state.extracted_skills) > 0

    scores = final_state.scores
    print(f"Readiness Score: {scores.get('readiness_raw')}/100")
    print(f"Skill Coverage: {scores.get('skill_coverage', {}).get('value')}%")
    print(f"Critical Coverage: {scores.get('critical_coverage', {}).get('value')}%")
    print(f"Validation Passed: {final_state.validation_passed}")
    assert final_state.validation_passed is True

    print(f"Roadmap Items Generated: {len(final_state.roadmap)}")
    assert len(final_state.roadmap) > 0

    print("MULTI-AGENT PIPELINE TEST PASSED WITH 100% SUCCESS!")

def test_multi_agent_pipeline():
    asyncio.run(main())

if __name__ == "__main__":
    asyncio.run(main())

