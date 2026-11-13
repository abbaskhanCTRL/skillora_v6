export type ReadinessDimension = {
  label: string;
  short: string;
  value: number;
  weight: number;
  color: string;
};
export type Skill = {
  name: string;
  level: number;
  required: number;
  category: string;
  evidence: string;
  criticality: "Critical" | "High" | "Medium";
};
export type Job = {
  id: string;
  title: string;
  company: string;
  location: string;
  remote: boolean;
  source: "Arbeitnow" | "Adzuna";
  match: number;
  salary: string;
  trend: string;
  skills: string[];
};

export const readiness: ReadinessDimension[] = [
  {
    label: "Skill Coverage",
    short: "Skills",
    value: 78,
    weight: 35,
    color: "#2E5BFF",
  },
  {
    label: "Critical Coverage",
    short: "Critical",
    value: 69,
    weight: 30,
    color: "#00DFC1",
  },
  {
    label: "Semantic Match",
    short: "Semantic",
    value: 81,
    weight: 15,
    color: "#D0BCFF",
  },
  {
    label: "Experience Fit",
    short: "Experience",
    value: 72,
    weight: 10,
    color: "#F5B544",
  },
  {
    label: "Market Alignment",
    short: "Market",
    value: 70,
    weight: 10,
    color: "#49FCDD",
  },
];
export const overallReadiness = 74;

export const skills: Skill[] = [
  {
    name: "Python",
    level: 82,
    required: 85,
    category: "Programming",
    evidence: "Projects · Skills section",
    criticality: "Critical",
  },
  {
    name: "SQL",
    level: 48,
    required: 82,
    category: "Data",
    evidence: "No recent work sample",
    criticality: "Critical",
  },
  {
    name: "React",
    level: 78,
    required: 75,
    category: "Frontend",
    evidence: "Product dashboard · 2024",
    criticality: "High",
  },
  {
    name: "TypeScript",
    level: 66,
    required: 76,
    category: "Programming",
    evidence: "Skills section",
    criticality: "High",
  },
  {
    name: "AWS",
    level: 52,
    required: 72,
    category: "Cloud",
    evidence: "Deployment project",
    criticality: "High",
  },
  {
    name: "Docker",
    level: 70,
    required: 68,
    category: "Cloud",
    evidence: "Platform project · 2024",
    criticality: "Medium",
  },
  {
    name: "Git",
    level: 85,
    required: 70,
    category: "Tools",
    evidence: "4 project repositories",
    criticality: "Medium",
  },
  {
    name: "REST APIs",
    level: 74,
    required: 78,
    category: "Backend",
    evidence: "API integration project",
    criticality: "High",
  },
  {
    name: "Machine Learning",
    level: 62,
    required: 76,
    category: "AI",
    evidence: "Coursework · 2023",
    criticality: "High",
  },
  {
    name: "Data Analysis",
    level: 71,
    required: 74,
    category: "Data",
    evidence: "Experiment report",
    criticality: "Medium",
  },
  {
    name: "Node.js",
    level: 73,
    required: 70,
    category: "Backend",
    evidence: "API service",
    criticality: "Medium",
  },
  {
    name: "CI/CD",
    level: 55,
    required: 68,
    category: "DevOps",
    evidence: "Not listed",
    criticality: "Medium",
  },
  {
    name: "Communication",
    level: 77,
    required: 72,
    category: "Core",
    evidence: "Team project summary",
    criticality: "Medium",
  },
  {
    name: "System Design",
    level: 59,
    required: 75,
    category: "Architecture",
    evidence: "Not listed",
    criticality: "High",
  },
  {
    name: "Statistics",
    level: 64,
    required: 70,
    category: "Data",
    evidence: "Education section",
    criticality: "Medium",
  },
  {
    name: "Testing",
    level: 57,
    required: 70,
    category: "Quality",
    evidence: "Unit tests in portfolio",
    criticality: "Medium",
  },
  {
    name: "Kubernetes",
    level: 32,
    required: 67,
    category: "Cloud",
    evidence: "Not listed",
    criticality: "Medium",
  },
  {
    name: "Prompt Engineering",
    level: 72,
    required: 74,
    category: "AI",
    evidence: "Copilot prototype",
    criticality: "Medium",
  },
];

const jobSeeds = [
  [
    "Platform Engineer",
    "Northstar Labs",
    "Remote · US",
    true,
    "Arbeitnow",
    86,
    "$125k–$160k",
    "+12% demand",
    ["Python", "Docker", "AWS"],
  ],
  [
    "Applied AI Engineer",
    "Orbit Systems",
    "New York, NY",
    false,
    "Adzuna",
    82,
    "$135k–$178k",
    "+18% demand",
    ["Python", "Machine Learning", "SQL"],
  ],
  [
    "Full-stack Engineer",
    "Fieldnote",
    "Remote · US",
    true,
    "Arbeitnow",
    79,
    "$118k–$150k",
    "+8% demand",
    ["React", "TypeScript", "REST APIs"],
  ],
  [
    "Data Product Engineer",
    "Morrow Data",
    "Austin, TX",
    true,
    "Adzuna",
    77,
    "$120k–$158k",
    "+15% demand",
    ["SQL", "Python", "Data Analysis"],
  ],
  [
    "ML Platform Developer",
    "Cloudshape",
    "Remote · US",
    true,
    "Arbeitnow",
    75,
    "$142k–$185k",
    "+21% demand",
    ["Python", "AWS", "Machine Learning"],
  ],
  [
    "Software Engineer II",
    "Common Thread",
    "Seattle, WA",
    false,
    "Adzuna",
    73,
    "$112k–$146k",
    "+6% demand",
    ["TypeScript", "React", "Testing"],
  ],
  [
    "Developer Experience Engineer",
    "Relay Works",
    "Remote · US",
    true,
    "Arbeitnow",
    72,
    "$121k–$155k",
    "+9% demand",
    ["Node.js", "CI/CD", "Docker"],
  ],
  [
    "Analytics Engineer",
    "Lattice Field",
    "Chicago, IL",
    true,
    "Adzuna",
    70,
    "$110k–$148k",
    "+11% demand",
    ["SQL", "Data Analysis", "Statistics"],
  ],
  [
    "AI Product Engineer",
    "Glasshouse AI",
    "Remote · US",
    true,
    "Arbeitnow",
    69,
    "$130k–$170k",
    "+19% demand",
    ["Python", "Prompt Engineering", "React"],
  ],
  [
    "Backend Engineer",
    "Cedarline",
    "Boston, MA",
    false,
    "Adzuna",
    67,
    "$116k–$152k",
    "+7% demand",
    ["REST APIs", "Node.js", "AWS"],
  ],
  [
    "Cloud Software Engineer",
    "Sundial Tech",
    "Remote · US",
    true,
    "Arbeitnow",
    65,
    "$128k–$166k",
    "+10% demand",
    ["Kubernetes", "Docker", "AWS"],
  ],
  [
    "Product Data Scientist",
    "Pine & Pixel",
    "Denver, CO",
    true,
    "Adzuna",
    63,
    "$120k–$164k",
    "+13% demand",
    ["Statistics", "Machine Learning", "SQL"],
  ],
] as const;
export const jobs: Job[] = jobSeeds.map(
  (
    [title, company, location, remote, source, match, salary, trend, jobSkills],
    index,
  ) => ({
    id: `sample-${String(index + 1).padStart(3, "0")}`,
    title,
    company,
    location,
    remote,
    source,
    match,
    salary,
    trend,
    skills: [...jobSkills],
  }),
);

export const agentNames = [
  "Resume",
  "Skill",
  "Job",
  "Gap",
  "Market",
  "Recommendation",
  "Learning",
  "Explainability",
  "Report",
  "Validation",
];
export const agentDescriptions = [
  "Extracting sections and evidence from the resume.",
  "Normalizing skills to the shared taxonomy.",
  "Resolving job requirements and seniority signals.",
  "Comparing demonstrated skills with target requirements.",
  "Checking skill demand and market context.",
  "Ranking roles by transparent compatibility.",
  "Sequencing a practical learning plan.",
  "Attaching evidence and reason codes.",
  "Building a readable analysis summary.",
  "Checking output consistency and provenance.",
];

export const marketSeries = [
  { quarter: "Q1 ’24", demand: 46, forecast: null },
  { quarter: "Q2 ’24", demand: 49, forecast: null },
  { quarter: "Q3 ’24", demand: 53, forecast: null },
  { quarter: "Q4 ’24", demand: 51, forecast: null },
  { quarter: "Q1 ’25", demand: 56, forecast: null },
  { quarter: "Q2 ’25", demand: 61, forecast: null },
  { quarter: "Q3 ’25", demand: 64, forecast: null },
  { quarter: "Q4 ’25", demand: 68, forecast: 68 },
  { quarter: "Q1 ’26", demand: null, forecast: 72 },
  { quarter: "Q2 ’26", demand: null, forecast: 75 },
  { quarter: "Q3 ’26", demand: null, forecast: 78 },
  { quarter: "Q4 ’26", demand: null, forecast: 81 },
];

export const roadmap = [
  {
    phase: "01",
    title: "Fundamentals",
    duration: "2–3 weeks",
    color: "#2E5BFF",
    items: [
      "SQL query patterns",
      "Relational data modeling",
      "Practice: analyze a public dataset",
    ],
  },
  {
    phase: "02",
    title: "Core Stack",
    duration: "3–4 weeks",
    color: "#00DFC1",
    items: [
      "TypeScript API patterns",
      "Cloud deployment basics",
      "Practice: ship a typed service",
    ],
  },
  {
    phase: "03",
    title: "Advanced",
    duration: "4–6 weeks",
    color: "#D0BCFF",
    items: [
      "System design trade-offs",
      "Model serving foundations",
      "Practice: document a production architecture",
    ],
  },
];

export const sampleOutcomes = [
  {
    role: "Software Engineer",
    company: "Sample organization",
    status: "Interviewed",
    date: "2025-11-04",
  },
  {
    role: "Platform Engineer",
    company: "Sample organization",
    status: "Applied",
    date: "2025-10-26",
  },
];

export const copilotAnswer =
  "SQL is your highest-priority gap in this sample analysis. It is marked critical because it appears in 7 of 12 compared role requirements, while the resume currently has limited evidence. A focused practice project that joins and explains a dataset would improve both your proficiency evidence and role compatibility. This is guidance from sample data, not a hiring prediction.";
