import json
import os
import re

def slugify(text: str) -> str:
    s = text.lower()
    s = re.sub(r'[^a-z0-9]+', '-', s).strip('-')
    return s

def make_role(
    title: str,
    industry: str,
    domain: str,
    role_family: str,
    specialization: str,
    level: str,
    description: str,
    aliases: list[str],
    skills: list[tuple[str, str, float, float]], # (name, importance, level, min_years)
    source_code: str = ""
) -> dict:
    return {
        "title": title,
        "slug": slugify(title),
        "industry": industry,
        "domain": domain,
        "role_family": role_family,
        "specialization": specialization,
        "experience_level": level,
        "description": description,
        "source": "O*NET / ESCO / Skillora Standard",
        "source_code": source_code,
        "region": "Global",
        "is_active": True,
        "aliases": aliases,
        "requirements": [
            {
                "skill_name": s[0],
                "canonical_skill_id": slugify(s[0]),
                "importance": s[1],
                "expected_level": s[2],
                "min_years": s[3]
            }
            for s in skills
        ]
    }

# Let's define the comprehensive role dictionary grouped by domains
roles = []

# ==============================================================================
# 1. ARTIFICIAL INTELLIGENCE & MACHINE LEARNING (30+ roles)
# ==============================================================================
ai_roles = [
    ("AI Engineer", "Data & Artificial Intelligence", "Artificial Intelligence", "AI Engineering", "Core AI Development", "Mid-Level",
     "Designs and implements production AI systems, LLM pipelines, and cognitive agent workflows.",
     ["Artificial Intelligence Engineer", "AI Developer", "AI Software Engineer", "Cognitive Systems Engineer"],
     [("Python", "required", 0.80, 2.0), ("Machine Learning", "required", 0.75, 2.0), ("FastAPI", "required", 0.70, 1.0), ("Docker", "preferred", 0.70, 1.0), ("PyTorch", "required", 0.75, 1.5)]),
    
    ("Machine Learning Engineer", "Data & Artificial Intelligence", "Machine Learning", "Model Engineering", "Applied ML", "Mid-Level",
     "Builds, trains, evaluates, and deploys predictive machine learning models into production.",
     ["ML Engineer", "MLE", "Applied ML Engineer", "Machine Learning Specialist"],
     [("Python", "required", 0.85, 3.0), ("Machine Learning", "required", 0.85, 3.0), ("Scikit-learn", "required", 0.80, 2.0), ("Pandas", "required", 0.80, 2.0), ("Docker", "preferred", 0.70, 1.0)]),

    ("Senior Machine Learning Engineer", "Data & Artificial Intelligence", "Machine Learning", "Model Engineering", "Production Scale ML", "Senior",
     "Architects scalable end-to-end ML architectures, high-throughput model inferencing, and distributed training systems.",
     ["Senior MLE", "Lead ML Engineer", "Staff Machine Learning Engineer"],
     [("Python", "required", 0.90, 5.0), ("Machine Learning", "required", 0.90, 5.0), ("Kubernetes", "required", 0.80, 3.0), ("PyTorch", "required", 0.85, 3.0), ("System Design", "required", 0.85, 4.0)]),

    ("Generative AI Engineer", "Data & Artificial Intelligence", "Artificial Intelligence", "Generative Systems", "LLMs & Multimodal", "Mid-Level",
     "Specializes in developing foundation model applications, retrieval-augmented generation (RAG), and prompt orchestration.",
     ["GenAI Engineer", "LLM Application Developer", "Foundation Model Engineer"],
     [("Python", "required", 0.85, 2.0), ("RAG", "required", 0.80, 1.5), ("Vector Databases", "required", 0.75, 1.0), ("FastAPI", "required", 0.75, 2.0), ("LangChain", "preferred", 0.70, 1.0)]),

    ("Agentic AI Engineer", "Data & Artificial Intelligence", "Artificial Intelligence", "Autonomous Agents", "Multi-Agent Systems", "Senior",
     "Architects autonomous and collaborative multi-agent reasoning graphs, tool orchestration, and goal-directed systems.",
     ["AI Agent Engineer", "Autonomous Systems Architect", "Multi-Agent AI Engineer"],
     [("Python", "required", 0.90, 3.0), ("Machine Learning", "required", 0.80, 3.0), ("System Design", "required", 0.85, 3.0), ("Microservices", "required", 0.80, 2.0), ("FastAPI", "required", 0.80, 2.0)]),

    ("MLOps Engineer", "Data & Artificial Intelligence", "Machine Learning", "ML Operations", "Pipelines & Monitoring", "Mid-Level",
     "Maintains CI/CD pipelines for ML models, feature stores, drift detection, and continuous model retraining infrastructure.",
     ["Machine Learning Operations Engineer", "ML Infrastructure Engineer", "ML Platform Engineer"],
     [("Python", "required", 0.80, 2.5), ("Docker", "required", 0.80, 2.0), ("Kubernetes", "required", 0.80, 2.0), ("CI/CD", "required", 0.75, 2.0), ("MLflow", "preferred", 0.75, 1.5)]),

    ("Computer Vision Engineer", "Data & Artificial Intelligence", "Computer Vision", "Perception Systems", "Image & Video Processing", "Mid-Level",
     "Develops image segmentation, object detection, spatial tracking, and visual perception neural networks.",
     ["CV Engineer", "Vision AI Specialist", "Visual Perception Engineer"],
     [("Python", "required", 0.85, 2.5), ("PyTorch", "required", 0.80, 2.0), ("OpenCV", "required", 0.85, 2.0), ("Machine Learning", "required", 0.80, 2.0), ("C++", "preferred", 0.70, 1.0)]),

    ("NLP Engineer", "Data & Artificial Intelligence", "Natural Language Processing", "Language Technology", "Text Analytics & Speech", "Mid-Level",
     "Designs transformer architectures, sentiment classifiers, entity extractors, and multilingual language models.",
     ["Natural Language Processing Engineer", "Language Model Engineer", "Computational Linguist"],
     [("Python", "required", 0.85, 2.5), ("NLP", "required", 0.85, 2.5), ("Transformers", "required", 0.80, 2.0), ("PyTorch", "required", 0.80, 2.0), ("Pandas", "preferred", 0.75, 2.0)]),

    ("AI Research Scientist", "Data & Artificial Intelligence", "Artificial Intelligence", "AI Research", "Algorithmic Discovery", "Senior",
     "Conducts foundational research in deep learning paradigms, mathematical optimization, and novel model architectures.",
     ["Research Scientist - AI", "Deep Learning Scientist", "Applied Research Scientist"],
     [("Python", "required", 0.90, 4.0), ("PyTorch", "required", 0.90, 4.0), ("Mathematics", "required", 0.90, 4.0), ("Machine Learning", "required", 0.90, 4.0), ("Algorithms", "required", 0.85, 4.0)]),

    ("Responsible AI & Governance Specialist", "Data & Artificial Intelligence", "Artificial Intelligence", "AI Ethics & Safety", "Trust & Safety", "Mid-Level",
     "Audits algorithmic fairness, bias mitigation, explainability, compliance with EU AI Act, and data lineage in AI systems.",
     ["AI Ethics Analyst", "AI Safety Engineer", "AI Compliance Specialist", "Responsible AI Auditor"],
     [("Python", "required", 0.70, 2.0), ("Data Governance", "required", 0.80, 2.0), ("Risk Management", "required", 0.80, 2.0), ("Machine Learning", "required", 0.70, 2.0), ("Auditing", "preferred", 0.70, 1.5)]),

    ("Robotics Perception Engineer", "Data & Artificial Intelligence", "Robotics", "Autonomous Navigation", "Sensors & SLAM", "Mid-Level",
     "Integrates LiDAR, camera point clouds, state estimation, and sensor fusion for robotic autonomous navigation.",
     ["Robotics Software Engineer", "SLAM Engineer", "Autonomous Vehicle Perception Engineer"],
     [("C++", "required", 0.85, 3.0), ("Python", "required", 0.80, 2.0), ("ROS", "required", 0.80, 2.0), ("Computer Vision", "required", 0.75, 2.0), ("Linux", "preferred", 0.75, 2.0)]),

    ("Prompt Engineer & Evaluation Specialist", "Data & Artificial Intelligence", "Artificial Intelligence", "Model Evaluation", "Prompting & Benchmarking", "Junior",
     "Curates benchmark evaluation suites, automated rubric scoring, and structured prompt pipelines for foundation models.",
     ["Prompt Engineer", "LLM Evaluation Specialist", "AI Prompt Designer"],
     [("Python", "required", 0.75, 1.0), ("Prompt Engineering", "required", 0.85, 1.0), ("LLMs", "required", 0.80, 1.0), ("Data Analysis", "required", 0.70, 1.0)]),

    ("Deep Learning Engineer", "Data & Artificial Intelligence", "Machine Learning", "Deep Learning", "Neural Network Architecture", "Mid-Level",
     "Designs and trains deep neural networks, diffusion models, and generative adversarial architectures.",
     ["Neural Network Engineer", "DL Specialist", "Deep Learning Developer"],
     [("Python", "required", 0.85, 3.0), ("PyTorch", "required", 0.85, 2.5), ("TensorFlow", "preferred", 0.75, 2.0), ("Machine Learning", "required", 0.80, 2.5), ("CUDA", "preferred", 0.70, 1.0)]),

    ("Speech & Audio AI Engineer", "Data & Artificial Intelligence", "Artificial Intelligence", "Audio Intelligence", "ASR & TTS", "Mid-Level",
     "Builds automatic speech recognition, voice synthesis, acoustic modeling, and audio signal processing networks.",
     ["ASR Engineer", "Audio ML Specialist", "Voice AI Engineer"],
     [("Python", "required", 0.80, 2.5), ("Signal Processing", "required", 0.80, 2.0), ("PyTorch", "required", 0.75, 2.0), ("Machine Learning", "required", 0.75, 2.0)]),

    ("AI Solutions Architect", "Data & Artificial Intelligence", "Artificial Intelligence", "AI Architecture", "Enterprise AI Integration", "Lead / Principal",
     "Designs enterprise-grade generative AI roadmaps, secure cloud AI topologies, and scalable production agent architectures.",
     ["Chief AI Architect", "Enterprise AI Solutions Architect", "Principal AI Architect"],
     [("System Design", "required", 0.90, 5.0), ("Python", "required", 0.80, 4.0), ("Cloud Architecture", "required", 0.85, 5.0), ("Machine Learning", "required", 0.80, 4.0), ("Security", "required", 0.80, 4.0)]),
]

for r in ai_roles:
    roles.append(make_role(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8]))

print(f"Added AI roles: {len(roles)}")
