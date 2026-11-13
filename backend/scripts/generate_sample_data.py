"""
Generate reproducible synthetic resumes (~100) and jobs (~500)
Seed: 42
Label source: generator_truth
is_synthetic: true
"""
import json
import random
import uuid
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "samples"
DATA_DIR.mkdir(parents=True, exist_ok=True)

RANDOM_SEED = 42
random.seed(RANDOM_SEED)

CANONICAL_SKILLS = [
    "Python", "TypeScript", "JavaScript", "React", "Next.js", "Node.js",
    "FastAPI", "Django", "Docker", "Kubernetes", "PostgreSQL", "SQL",
    "Redis", "Machine Learning", "PyTorch", "TensorFlow", "Scikit-Learn",
    "Pandas", "NumPy", "Git", "CI/CD", "Linux", "REST APIs", "GraphQL",
    "Tailwind CSS", "CSS", "HTML", "Natural Language Processing",
    "Deep Learning", "Prompt Engineering", "RAG", "Celery", "SQLAlchemy",
    "Alembic", "spaCy", "RapidFuzz", "Pydantic", "Unit Testing",
    "Integration Testing", "Data Structures", "System Design",
    "Cloud Computing", "Terraform", "Prometheus", "Grafana",
    "Microservices", "Message Queues", "Vector Databases",
    "Large Language Models", "Agile Methodologies"
]

ROLES = [
    ("Backend Engineer", ["Python", "FastAPI", "PostgreSQL", "Docker", "REST APIs", "Redis", "SQLAlchemy"]),
    ("Full Stack Engineer", ["TypeScript", "React", "Next.js", "Node.js", "Tailwind CSS", "PostgreSQL", "Git"]),
    ("AI / ML Engineer", ["Python", "Machine Learning", "PyTorch", "Scikit-Learn", "Deep Learning", "RAG", "Vector Databases"]),
    ("DevOps & Cloud Engineer", ["Docker", "Kubernetes", "Linux", "CI/CD", "Terraform", "Cloud Computing", "Prometheus"]),
    ("Data Engineer", ["Python", "SQL", "PostgreSQL", "Pandas", "NumPy", "Redis", "Message Queues"])
]

FIRST_NAMES = ["Alex", "Jordan", "Taylor", "Morgan", "Sam", "Chris", "Pat", "Robin", "Casey", "Avery", "Jamie", "Riley", "Priya", "Rahul", "Dharak", "Abbas", "Elena", "Marcus", "Chen", "Wei"]
LAST_NAMES = ["Smith", "Patel", "Johnson", "Lee", "Garcia", "Kim", "Taylor", "Khan", "Dave", "Muller", "Novak", "Dubois", "Sato", "Watanabe", "Gupta"]

def generate_resumes(count=100):
    resumes = []
    for i in range(count):
        rid = str(uuid.uuid4())
        name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
        role_title, core_skills = random.choice(ROLES)
        extra_skills = random.sample(CANONICAL_SKILLS, k=random.randint(3, 7))
        planted_skills = list(dict.fromkeys(core_skills + extra_skills))
        
        years_exp = random.randint(1, 12)
        
        # Build text sections
        text_lines = [
            f"{name}",
            f"{role_title} | {years_exp} Years of Experience",
            f"Email: candidate_{i+1}@example.com | Location: Remote",
            "",
            "PROFESSIONAL SUMMARY:",
            f"Results-driven {role_title} with {years_exp} years designing, building, and deploying scalable software systems.",
            "",
            "SKILLS:",
            ", ".join(planted_skills),
            "",
            "PROFESSIONAL EXPERIENCE:",
            f"Senior Engineer at TechNova Corp (2020 - Present)",
            f"- Architected distributed systems using {', '.join(planted_skills[:3])} delivering 99.99% SLA.",
            f"- Automated CI/CD deployments and scaled databases with {', '.join(planted_skills[3:5])}.",
            "",
            "Software Engineer at Global Systems Inc (2017 - 2020)",
            f"- Implemented high-throughput REST APIs and business logic using {', '.join(planted_skills[:2])}.",
            f"- Collaborated in agile sprints with cross-functional product and engineering teams.",
            "",
            "EDUCATION:",
            "Bachelor of Science in Computer Science, Tech Institute (Graduated 2017)",
            "",
            "PROJECTS:",
            f"Distributed Workforce Intelligence Engine: Built with {', '.join(planted_skills[:4])} featuring real-time stream processing."
        ]
        raw_text = "\n".join(text_lines)
        
        resumes.append({
            "id": rid,
            "candidate_name": name,
            "title": f"{role_title}",
            "years_experience": years_exp,
            "raw_text": raw_text,
            "ground_truth_skills": planted_skills,
            "is_synthetic": True,
            "label_source": "generator_truth"
        })
    return resumes

def generate_jobs(count=500):
    jobs = []
    companies = ["Acme Cloud", "Starlight AI", "DataStream Systems", "ScaleWorks", "Hyperion Analytics", "AeroSoft", "OmniTech", "Vanguard Engineering"]
    for i in range(count):
        jid = str(uuid.uuid4())
        role_title, core_skills = random.choice(ROLES)
        company = random.choice(companies)
        years_req = random.choice([1, 2, 3, 5, 7])
        
        req_sample = random.sample(core_skills, k=min(len(core_skills), random.randint(3, 5)))
        pref_sample = random.sample([s for s in CANONICAL_SKILLS if s not in req_sample], k=random.randint(2, 4))
        
        req_items = [{"name": s, "importance": "required", "expected_level": 0.70} for s in req_sample]
        pref_items = [{"name": s, "importance": "preferred", "expected_level": 0.50} for s in pref_sample]
        
        jd_lines = [
            f"Job Title: {role_title}",
            f"Company: {company}",
            f"Experience Required: {years_req}+ years",
            "",
            "About the Role:",
            f"{company} is looking for an exceptional {role_title} to build our next generation platform.",
            "",
            "Key Requirements (Mandatory):",
            "\n".join([f"- Deep expertise with {s['name']}" for s in req_items]),
            "",
            "Preferred Qualifications:",
            "\n".join([f"- Familiarity with {s['name']}" for s in pref_items]),
            "",
            "Responsibilities:",
            "- Lead design and implementation of fault-tolerant services.",
            "- Work closely with product, ML, and QA teams.",
            "- Ensure test-driven reliability and observability across all environments."
        ]
        
        jobs.append({
            "id": jid,
            "title": role_title,
            "company": company,
            "years_required": years_req,
            "description": "\n".join(jd_lines),
            "requirements": req_items + pref_items,
            "is_synthetic": True,
            "label_source": "generator_truth"
        })
    return jobs

def main():
    print(f"Generating synthetic datasets with seed {RANDOM_SEED}...")
    resumes = generate_resumes(100)
    jobs = generate_jobs(500)
    
    resumes_path = DATA_DIR / "sample_resumes.json"
    jobs_path = DATA_DIR / "sample_jobs.json"
    
    with open(resumes_path, "w", encoding="utf-8") as f:
        json.dump(resumes, f, indent=2)
    with open(jobs_path, "w", encoding="utf-8") as f:
        json.dump(jobs, f, indent=2)
        
    print(f"Saved {len(resumes)} synthetic resumes to {resumes_path}")
    print(f"Saved {len(jobs)} synthetic jobs to {jobs_path}")

if __name__ == "__main__":
    main()

