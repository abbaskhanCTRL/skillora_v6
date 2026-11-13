/**
 * Institutional Career Intelligence API Client (Phase 7)
 * Connects frontend workspaces to multi-tenant institutional services:
 * - Organization & Academic Hierarchy Management
 * - Candidate Consent & Scoped Data Sharing
 * - Course Catalog & Human-in-the-Loop Syllabus AI Skill Extraction
 * - Program Taxonomy Coverage & Curriculum-to-Market Gap Analyzer
 * - Privacy-Preserving Cohort Skill Heatmaps (< 5 suppression)
 * - Career Advisor Workspace & Scoped Profile Viewer
 * - AES-256 Encrypted Advisor Notes
 * - Departmental Roadmap Templates & Personalized Candidate Adoption
 * - Consented Placement Analytics (n >= 30) & CSV/JSON Reports
 */

import { apiRequest } from "./api";

export type InstitutionalRole =
  | "org_owner"
  | "inst_admin"
  | "career_advisor"
  | "faculty"
  | "inst_analyst"
  | "placement_officer";

export interface Organization {
  id: string;
  tenant_id: string;
  name: string;
  slug: string;
  org_type: string;
  website?: string | null;
  contact_email: string;
  is_active: boolean;
  created_at: string;
  user_role?: InstitutionalRole;
}

export interface OrgMembership {
  id: string;
  user_id: string;
  organization_id: string;
  role: InstitutionalRole;
  title?: string | null;
  department?: string | null;
  is_active: boolean;
  created_at: string;
  email?: string;
  full_name?: string;
}

export interface Department {
  id: string;
  organization_id: string;
  name: string;
  code: string;
  description?: string | null;
  created_at: string;
}

export interface AcademicProgram {
  id: string;
  organization_id: string;
  department_id: string;
  name: string;
  code: string;
  degree_level?: string | null;
  graduation_credits?: number | null;
  created_at: string;
}

export interface Cohort {
  id: string;
  organization_id: string;
  program_id: string;
  name: string;
  enrollment_year: number;
  expected_graduation_year?: number | null;
  is_active: boolean;
  created_at: string;
  student_count?: number;
}

export interface CohortStudent {
  id: string;
  cohort_id: string;
  user_id: string;
  student_identifier?: string | null;
  status: string;
  email?: string;
  full_name?: string;
  consent_active?: boolean;
}

export interface InstitutionalDataShare {
  id: string;
  organization_id: string;
  candidate_id: string;
  share_scopes: string[];
  status: "active" | "revoked" | "expired";
  expires_at?: string | null;
  revoked_at?: string | null;
  created_at: string;
  organization_name?: string;
  candidate_email?: string;
  candidate_name?: string;
}

export interface Course {
  id: string;
  organization_id: string;
  program_id: string;
  course_code: string;
  course_name: string;
  credits: number;
  semester?: number | null;
  description?: string | null;
  syllabus_text?: string | null;
  created_at: string;
  mapped_skills_count?: number;
}

export interface CourseSkillMapping {
  id: string;
  course_id: string;
  canonical_skill_id: string;
  skill_name: string;
  extraction_confidence: number;
  evidence_snippet?: string | null;
  review_status: "pending_review" | "approved" | "rejected";
  reviewer_notes?: string | null;
  source_type: string;
  created_at: string;
}

export interface ProgramCurriculumCoverage {
  program_id: string;
  program_name: string;
  total_courses: number;
  total_approved_skills: number;
  unique_canonical_skills_count: number;
  overall_coverage_pct: number;
  category_coverage: Record<
    string,
    {
      category_name: string;
      covered_skills_count: number;
      total_taxonomy_skills_count: number;
      coverage_pct: number;
      covered_skills: string[];
    }
  >;
}

export interface MarketGapItem {
  canonical_skill_id: string;
  skill_name: string;
  category: string;
  market_demand_frequency: number;
  importance: string;
}

export interface MarketGapAnalysis {
  program_id: string;
  target_role: string;
  market_alignment_score: number;
  alignment_pct: number;
  sample_jobs_analyzed: number;
  critical_gaps: MarketGapItem[];
  important_gaps: MarketGapItem[];
  foundational_prerequisites: MarketGapItem[];
  curriculum_surplus: {
    canonical_skill_id: string;
    skill_name: string;
    category: string;
    context: string;
  }[];
  actionable_recommendations: string[];
  methodological_disclaimer: string;
}

export interface CohortSkillAnalytics {
  cohort_id: string;
  consented_students_count?: number;
  eligible_sample_size?: number;
  total_skills_analyzed?: number;
  suppressed_cells_count?: number;
  skills: {
    canonical_skill_id: string;
    skill_name: string;
    category: string;
    student_count: number;
    coverage_pct: number;
    avg_proficiency: number;
  }[];
  category_coverage?: Record<string, number>;
  privacy_note?: string;
  privacy_suppression?: boolean;
  message?: string;
}

export interface CohortHeatmap {
  organization_id: string;
  cohorts: { id: string; name: string }[];
  skills: { canonical_skill_id: string; skill_name: string; category: string }[];
  matrix: {
    cohort_id: string;
    cohort_name: string;
    skills: {
      canonical_skill_id: string;
      coverage_pct: number;
      student_count: number;
      is_suppressed: boolean;
    }[];
  }[];
  small_cell_threshold: number;
  privacy_disclaimer: string;
}

export interface ConsentedStudentListItem {
  student_id: string;
  student_name?: string;
  student_email?: string;
  consented_scopes?: string[];
  share_status?: string;
}

export interface AdvisorStudentProfile {
  student_id: string;
  student_name: string;
  student_email: string;
  consented_scopes: string[];
  consent_granted_at: string;
  consent_expires_at?: string | null;
  headline?: string | null;
  target_role?: string | null;
  verified_skills?: {
    id: string;
    canonical_id: string;
    skill_name: string;
    category: string;
    source: string;
    self_proficiency: number;
  }[];
  roadmap_items?: {
    id: string;
    phase: string;
    title: string;
    target_skill: string;
    completed: boolean;
  }[];
  evidence_summary?: {
    total_skills: number;
    skills_with_evidence: number;
    verified_assessments: number;
    projects_completed: number;
  };
}

export interface AdvisorNote {
  id: string;
  student_id: string;
  advisor_id: string;
  note_text: string;
  is_shared_with_student: boolean;
  created_at: string;
  updated_at: string;
}

export interface RoadmapTemplate {
  id: string;
  organization_id: string;
  program_id?: string | null;
  title: string;
  target_role: string;
  skill_clusters: string[];
  learning_activities?: Record<string, unknown>[];
  milestones?: Record<string, unknown>[];
  created_at: string;
}

export interface PlacementAnalytics {
  organization_id: string;
  status: string;
  privacy_suppression?: boolean;
  reason?: string;
  minimum_required_cohort_size?: number;
  consented_candidates_count?: number;
  consented_candidate_cohort_size?: number;
  total_reported_applications?: number;
  status_breakdown?: Record<string, number>;
  descriptive_interview_rate_pct?: number;
  descriptive_offer_rate_pct?: number;
  disclaimer?: string;
  message?: string;
}

// ============================================================================
// API Calls
// ============================================================================

export const InstitutionalApi = {
  // Organizations
  async listMyOrgs(): Promise<Organization[]> {
    const res = await apiRequest<{ data: Organization[] }>("/institutions/my-organizations");
    return res.data;
  },

  async createOrg(payload: {
    name: string;
    org_type: string;
    website?: string;
    contact_email: string;
  }): Promise<Organization> {
    const res = await apiRequest<{ data: Organization }>("/institutions/create", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  async getOrg(orgId: string): Promise<Organization> {
    const res = await apiRequest<{ data: Organization }>(`/institutions/${orgId}`);
    return res.data;
  },

  // Members & RBAC
  async listMembers(orgId: string): Promise<OrgMembership[]> {
    const res = await apiRequest<{ data: OrgMembership[] }>(`/institutions/${orgId}/members`);
    return res.data;
  },

  async inviteMember(
    orgId: string,
    payload: { email: string; role: InstitutionalRole; department?: string; title?: string }
  ): Promise<OrgMembership> {
    const res = await apiRequest<{ data: OrgMembership }>(`/institutions/${orgId}/members/invite`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  async removeMember(orgId: string, memberId: string): Promise<{ success: boolean }> {
    const res = await apiRequest<{ success: boolean }>(`/institutions/${orgId}/members/${memberId}`, {
      method: "DELETE",
    });
    return res;
  },

  // Academic Hierarchy: Departments
  async listDepartments(orgId: string): Promise<Department[]> {
    const res = await apiRequest<{ data: Department[] }>(`/institutions/${orgId}/departments`);
    return res.data;
  },

  async createDepartment(
    orgId: string,
    payload: { name: string; code: string; description?: string }
  ): Promise<Department> {
    const res = await apiRequest<{ data: Department }>(`/institutions/${orgId}/departments`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  // Academic Programs
  async listPrograms(orgId: string, departmentId?: string): Promise<AcademicProgram[]> {
    const query = departmentId ? `?department_id=${departmentId}` : "";
    const res = await apiRequest<{ data: AcademicProgram[] }>(`/institutions/${orgId}/programs${query}`);
    return res.data;
  },

  async createProgram(
    orgId: string,
    payload: {
      department_id: string;
      name: string;
      code: string;
      degree_level?: string;
      graduation_credits?: number;
    }
  ): Promise<AcademicProgram> {
    const res = await apiRequest<{ data: AcademicProgram }>(`/institutions/${orgId}/programs`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  // Cohorts
  async listCohorts(orgId: string, programId?: string): Promise<Cohort[]> {
    const query = programId ? `?program_id=${programId}` : "";
    const res = await apiRequest<{ data: Cohort[] }>(`/institutions/${orgId}/cohorts${query}`);
    return res.data;
  },

  async createCohort(
    orgId: string,
    payload: {
      program_id: string;
      name: string;
      enrollment_year: number;
      expected_graduation_year?: number;
    }
  ): Promise<Cohort> {
    const res = await apiRequest<{ data: Cohort }>(`/institutions/${orgId}/cohorts`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  async listCohortStudents(orgId: string, cohortId: string): Promise<CohortStudent[]> {
    const res = await apiRequest<{ data: CohortStudent[] }>(`/institutions/${orgId}/cohorts/${cohortId}/students`);
    return res.data;
  },

  async addStudentToCohort(
    orgId: string,
    cohortId: string,
    payload: { user_id?: string; email?: string; student_identifier?: string }
  ): Promise<Record<string, unknown>> {
    const res = await apiRequest<{ data: Record<string, unknown> }>(`/institutions/${orgId}/cohorts/${cohortId}/students`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  async importStudentsCsv(
    orgId: string,
    formData: FormData
  ): Promise<{ imported_count: number; errors_count: number; errors: Record<string, unknown>[] }> {
    const res = await apiRequest<{ data: { imported_count: number; errors_count: number; errors: Record<string, unknown>[] } }>(
      `/institutions/${orgId}/import/students-csv`,
      {
        method: "POST",
        body: formData,
      }
    );
    return res.data;
  },

  // Candidate Data Sharing & Granular Consent
  async listMyShares(): Promise<InstitutionalDataShare[]> {
    const res = await apiRequest<{ data: InstitutionalDataShare[] }>("/institutions/shares/my");
    return res.data;
  },

  async grantShare(payload: {
    organization_id: string;
    share_scopes: string[];
    expires_in_days?: number;
  }): Promise<InstitutionalDataShare> {
    const res = await apiRequest<{ data: InstitutionalDataShare }>("/institutions/shares", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  async revokeShare(shareId: string): Promise<{ success: boolean }> {
    const res = await apiRequest<{ data: Record<string, unknown> }>(`/institutions/shares/${shareId}/revoke`, {
      method: "POST",
    });
    return { success: res.data?.status === "revoked" };
  },

  // Curriculum Intelligence
  async listCourses(orgId: string, programId?: string): Promise<Course[]> {
    const query = programId ? `?program_id=${programId}` : "";
    const res = await apiRequest<{ data: Course[] }>(`/institutions/${orgId}/courses${query}`);
    return res.data;
  },

  async createCourse(
    orgId: string,
    programId: string,
    payload: {
      course_code: string;
      course_name: string;
      credits: number;
      semester?: number;
      description?: string;
      syllabus_text?: string;
    }
  ): Promise<Course> {
    const res = await apiRequest<{ data: Course }>(`/institutions/${orgId}/programs/${programId}/courses`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return res.data;
  },

  async extractSkillsFromCourse(
    orgId: string,
    courseId: string,
    syllabusText: string
  ): Promise<CourseSkillMapping[]> {
    const res = await apiRequest<{ data: CourseSkillMapping[] }>(
      `/institutions/${orgId}/courses/${courseId}/extract-skills`,
      {
        method: "POST",
        body: JSON.stringify({ syllabus_text: syllabusText }),
      }
    );
    return res.data;
  },

  async listCourseMappings(
    orgId: string,
    courseId: string,
    statusFilter?: string
  ): Promise<CourseSkillMapping[]> {
    const query = statusFilter ? `?status_filter=${statusFilter}` : "";
    const res = await apiRequest<{ data: CourseSkillMapping[] }>(
      `/institutions/${orgId}/courses/${courseId}/mappings${query}`
    );
    return res.data;
  },

  async reviewCourseMapping(
    orgId: string,
    courseId: string,
    mappingId: string,
    payload: { review_status: "approved" | "rejected"; reviewer_notes?: string }
  ): Promise<CourseSkillMapping> {
    const res = await apiRequest<{ data: CourseSkillMapping }>(
      `/institutions/${orgId}/courses/${courseId}/mappings/${mappingId}/review`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
    return res.data;
  },

  async getProgramCurriculumCoverage(
    orgId: string,
    programId: string
  ): Promise<ProgramCurriculumCoverage> {
    const res = await apiRequest<{ data: ProgramCurriculumCoverage }>(
      `/institutions/${orgId}/programs/${programId}/coverage`
    );
    return res.data;
  },

  // Curriculum-to-Market Gap Analyzer
  async analyzeCurriculumMarketGap(
    orgId: string,
    programId: string,
    payload: { target_role?: string; location?: string; min_jobs_sample?: number }
  ): Promise<MarketGapAnalysis> {
    const res = await apiRequest<{ data: MarketGapAnalysis }>(
      `/institutions/${orgId}/programs/${programId}/market-gap`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
    return res.data;
  },

  // Cohort Skill Intelligence & Heatmap
  async getCohortSkillAnalytics(
    orgId: string,
    cohortId: string
  ): Promise<CohortSkillAnalytics> {
    const res = await apiRequest<{ data: CohortSkillAnalytics }>(
      `/institutions/${orgId}/cohorts/${cohortId}/skills/aggregate`
    );
    return res.data;
  },

  async getCohortSkillHeatmap(
    orgId: string,
    programId?: string
  ): Promise<CohortHeatmap> {
    const query = programId ? `?program_id=${programId}` : "";
    const res = await apiRequest<{ data: CohortHeatmap }>(
      `/institutions/${orgId}/cohorts/heatmap${query}`
    );
    return res.data;
  },

  // Career Advisor Workspace
  async listConsentedStudents(orgId: string): Promise<ConsentedStudentListItem[]> {
    const res = await apiRequest<{ data: ConsentedStudentListItem[] }>(`/institutions/${orgId}/advisor/students`);
    return res.data;
  },

  async getStudentScopedProfile(
    orgId: string,
    studentId: string
  ): Promise<AdvisorStudentProfile> {
    const res = await apiRequest<{ data: AdvisorStudentProfile }>(
      `/institutions/${orgId}/advisor/students/${studentId}/profile`
    );
    return res.data;
  },

  async listAdvisorNotes(orgId: string, studentId: string): Promise<AdvisorNote[]> {
    const res = await apiRequest<{ data: AdvisorNote[] }>(
      `/institutions/${orgId}/advisor/students/${studentId}/notes`
    );
    return res.data;
  },

  async createAdvisorNote(
    orgId: string,
    studentId: string,
    payload: { note_text: string; is_shared_with_student?: boolean }
  ): Promise<AdvisorNote> {
    const res = await apiRequest<{ data: AdvisorNote }>(
      `/institutions/${orgId}/advisor/students/${studentId}/notes`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
    return res.data;
  },

  // Institutional Roadmap Templates
  async listRoadmapTemplates(orgId: string, programId?: string): Promise<RoadmapTemplate[]> {
    const query = programId ? `?program_id=${programId}` : "";
    const res = await apiRequest<{ data: RoadmapTemplate[] }>(
      `/institutions/${orgId}/roadmaps/templates${query}`
    );
    return res.data;
  },

  async createRoadmapTemplate(
    orgId: string,
    payload: {
      title: string;
      target_role: string;
      target_skill_clusters: string[];
      program_id?: string;
      milestone_weeks?: number;
    }
  ): Promise<RoadmapTemplate> {
    const res = await apiRequest<{ data: RoadmapTemplate }>(
      `/institutions/${orgId}/roadmaps/templates`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
    return res.data;
  },

  async adoptRoadmapTemplate(
    orgId: string,
    templateId: string
  ): Promise<{
    template_title: string;
    created_items_count: number;
    personalized_new_items_count: number;
    roadmap_items: Record<string, unknown>[];
  }> {
    const res = await apiRequest<{ data: { template_title: string; created_items_count: number; personalized_new_items_count: number; roadmap_items: Record<string, unknown>[] } }>(
      `/institutions/${orgId}/roadmaps/templates/${templateId}/adopt`,
      {
        method: "POST",
      }
    );
    return res.data;
  },

  // Placement Outcomes
  async getPlacementAnalytics(
    orgId: string,
    programId?: string
  ): Promise<PlacementAnalytics> {
    const query = programId ? `?program_id=${programId}` : "";
    const res = await apiRequest<{ data: PlacementAnalytics }>(
      `/institutions/${orgId}/outcomes/analytics${query}`
    );
    return res.data;
  },

  // Reports
  async getReportJson(
    orgId: string,
    reportType: string,
    params: { program_id?: string; cohort_id?: string; target_role?: string } = {}
  ): Promise<Record<string, unknown>> {
    const queryParts = [`format=json`];
    if (params.program_id) queryParts.push(`program_id=${params.program_id}`);
    if (params.cohort_id) queryParts.push(`cohort_id=${params.cohort_id}`);
    if (params.target_role) queryParts.push(`target_role=${encodeURIComponent(params.target_role)}`);
    const query = `?${queryParts.join("&")}`;
    const res = await apiRequest<Record<string, unknown>>(`/institutions/${orgId}/reports/${reportType}${query}`);
    return res;
  },

  getReportCsvUrl(
    orgId: string,
    reportType: string,
    params: { program_id?: string; cohort_id?: string; target_role?: string } = {}
  ): string {
    const baseUrl = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1").replace(/\/$/, "");
    const queryParts = [`format=csv`];
    if (params.program_id) queryParts.push(`program_id=${params.program_id}`);
    if (params.cohort_id) queryParts.push(`cohort_id=${params.cohort_id}`);
    if (params.target_role) queryParts.push(`target_role=${encodeURIComponent(params.target_role)}`);
    return `${baseUrl}/institutions/${orgId}/reports/${reportType}?${queryParts.join("&")}`;
  },
};
