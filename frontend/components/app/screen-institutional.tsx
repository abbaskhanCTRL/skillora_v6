"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  GraduationCap,
  Building2,
  Users,
  BookOpen,
  TrendingUp,
  Shield,
  FileText,
  Upload,
  XCircle,
  AlertTriangle,
  Plus,
  RefreshCw,
  Lock,
  Download,
  Eye,
  Layers,
  Sparkles,
  ArrowRight,
  ShieldCheck,
  Check,
  Briefcase,
  ChevronRight,
  Info,
} from "lucide-react";
import { GlassEffect } from "@/components/ui/glass-effect";
import {
  InstitutionalApi,
  type Organization,
  type OrgMembership,
  type Department,
  type AcademicProgram,
  type Cohort,
  type CohortStudent,
  type Course,
  type CourseSkillMapping,
  type ProgramCurriculumCoverage,
  type MarketGapAnalysis,
  type CohortHeatmap,
  type AdvisorStudentProfile,
  type ConsentedStudentListItem,
  type AdvisorNote,
  type RoadmapTemplate,
  type PlacementAnalytics,
  type InstitutionalRole,
} from "@/lib/institutional-api";
import { Metric } from "@/components/app/screen-shared";

function getErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof Error) return err.message;
  if (typeof err === "string") return err;
  return fallback;
}

export function InstitutionalScreen() {
  const [activeTab, setActiveTab] = useState<
    | "overview"
    | "cohorts"
    | "curriculum"
    | "market-gap"
    | "cohort-skills"
    | "advisor"
    | "templates"
    | "outcomes"
    | "reports"
  >("overview");

  // Multi-tenant Org Context
  const [myOrgs, setMyOrgs] = useState<Organization[]>([]);
  const [selectedOrgId, setSelectedOrgId] = useState<string>("");
  const [loadingOrgs, setLoadingOrgs] = useState<boolean>(true);
  const [statusMessage, setStatusMessage] = useState<string>("");
  const [errorMessage, setErrorMessage] = useState<string>("");

  // Create Org Modal
  const [showCreateOrg, setShowCreateOrg] = useState(false);
  const [newOrgName, setNewOrgName] = useState("");
  const [newOrgType, setNewOrgType] = useState("university");
  const [newOrgEmail, setNewOrgEmail] = useState("");
  const [newOrgWebsite, setNewOrgWebsite] = useState("");

  const loadOrganizations = useCallback(async () => {
    setLoadingOrgs(true);
    setErrorMessage("");
    try {
      const orgs = await InstitutionalApi.listMyOrgs();
      setMyOrgs(orgs);
      if (orgs.length > 0 && !selectedOrgId) {
        setSelectedOrgId(orgs[0]?.id ?? "");
      }
    } catch (err: unknown) {
      setErrorMessage(getErrorMessage(err, "Failed to load institutions."));
    } finally {
      setLoadingOrgs(false);
    }
  }, [selectedOrgId]);

  useEffect(() => {
    loadOrganizations();
  }, [loadOrganizations]);

  const activeOrg = myOrgs.find((o) => o.id === selectedOrgId);

  const handleCreateOrg = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const created = await InstitutionalApi.createOrg({
        name: newOrgName,
        org_type: newOrgType,
        contact_email: newOrgEmail,
        website: newOrgWebsite || undefined,
      });
      setShowCreateOrg(false);
      setNewOrgName("");
      setNewOrgEmail("");
      setStatusMessage(`Institution "${created.name}" created successfully.`);
      await loadOrganizations();
      setSelectedOrgId(created.id);
    } catch (err: unknown) {
      setErrorMessage(getErrorMessage(err, "Failed to create institution."));
    }
  };

  return (
    <div className="flex flex-col gap-6 p-6 max-w-7xl mx-auto text-slate-100">
      {/* Disclaimer Banner */}
      <div className="flex items-center gap-3 p-3.5 rounded-xl border border-blue-500/30 bg-blue-950/20 text-xs text-blue-200">
        <Info className="w-4 h-4 text-blue-400 shrink-0" />
        <span>
          <strong>Institutional Career Intelligence:</strong> Explainable workforce analytics and curriculum gap
          benchmarking for universities and colleges. System is strictly decision-support; it is <strong>NOT</strong> an
          admissions scoring engine, automated rejection filter, or employment guarantor.
        </span>
      </div>

      {/* Header & Org Context Switcher */}
      <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60 shadow-xl">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div className="w-12 h-12 rounded-xl bg-gradient-to-tr from-indigo-600 to-purple-600 flex items-center justify-center shadow-lg shadow-indigo-500/20">
              <GraduationCap className="w-6 h-6 text-white" />
            </div>
            <div>
              <div className="flex items-center gap-3">
                <h1 className="text-2xl font-bold tracking-tight text-white">Institutional Workspace</h1>
                {activeOrg && (
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-medium border border-indigo-500/40 bg-indigo-950/40 text-indigo-300">
                    {activeOrg.org_type.toUpperCase()}
                  </span>
                )}
                {activeOrg?.user_role && (
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-950/60 text-emerald-400 border border-emerald-500/30">
                    Role: {activeOrg.user_role}
                  </span>
                )}
              </div>
              <p className="text-sm text-slate-400 mt-1">
                Multi-tenant academic hierarchy, curriculum intelligence, and privacy-preserving workforce analytics.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {myOrgs.length > 0 ? (
              <select
                value={selectedOrgId}
                onChange={(e) => setSelectedOrgId(e.target.value)}
                className="bg-slate-800/90 border border-slate-700 text-slate-200 text-sm rounded-lg px-3.5 py-2.5 focus:ring-2 focus:ring-indigo-500 focus:outline-none"
              >
                {myOrgs.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.name} ({o.org_type})
                  </option>
                ))}
              </select>
            ) : null}

            <button
              onClick={() => setShowCreateOrg(true)}
              className="flex items-center gap-2 px-4 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium transition shadow-md shadow-indigo-600/20"
            >
              <Plus className="w-4 h-4" />
              <span>New Institution</span>
            </button>
          </div>
        </div>

        {/* Global Notifications */}
        {statusMessage && (
          <div className="mt-4 p-3 rounded-lg bg-emerald-950/40 border border-emerald-500/40 text-emerald-300 text-xs flex items-center justify-between">
            <span>{statusMessage}</span>
            <button onClick={() => setStatusMessage("")} className="text-emerald-400 hover:underline">
              Dismiss
            </button>
          </div>
        )}
        {errorMessage && (
          <div className="mt-4 p-3 rounded-lg bg-red-950/40 border border-red-500/40 text-red-300 text-xs flex items-center justify-between">
            <span>{errorMessage}</span>
            <button onClick={() => setErrorMessage("")} className="text-red-400 hover:underline">
              Dismiss
            </button>
          </div>
        )}

        {/* Sub-navigation Tabs */}
        {activeOrg && (
          <div className="flex flex-wrap gap-2 mt-6 pt-4 border-t border-slate-800/80">
            {[
              { id: "overview", label: "Overview & Structure", icon: Building2 },
              { id: "cohorts", label: "Cohorts & Students", icon: Users },
              { id: "curriculum", label: "Curriculum Intelligence", icon: BookOpen },
              { id: "market-gap", label: "Curriculum-to-Market Gap", icon: TrendingUp },
              { id: "cohort-skills", label: "Cohort Heatmap", icon: Layers },
              { id: "advisor", label: "Advisor Workspace", icon: ShieldCheck },
              { id: "templates", label: "Roadmap Templates", icon: Sparkles },
              { id: "outcomes", label: "Placement Intelligence", icon: Briefcase },
              { id: "reports", label: "Reports & Exports", icon: FileText },
            ].map((tab) => {
              const Icon = tab.icon;
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id as typeof activeTab)}
                  className={`flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs font-medium transition ${
                    isActive
                      ? "bg-indigo-600 text-white shadow-sm shadow-indigo-600/30"
                      : "bg-slate-800/40 text-slate-400 hover:text-slate-200 hover:bg-slate-800"
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </div>
        )}
      </GlassEffect>

      {/* Main Workspace Body */}
      {loadingOrgs ? (
        <div className="flex items-center justify-center p-12 text-slate-400 text-sm">
          <RefreshCw className="w-5 h-5 animate-spin mr-2" />
          Loading institutional workspace...
        </div>
      ) : !activeOrg ? (
        <GlassEffect className="p-12 text-center rounded-2xl border border-slate-800 bg-slate-900/50">
          <Building2 className="w-12 h-12 text-indigo-400 mx-auto mb-4" />
          <h2 className="text-xl font-bold text-white mb-2">No Institution Registered</h2>
          <p className="text-slate-400 text-sm max-w-md mx-auto mb-6">
            Register your university, college, or training organization to establish multi-tenant workspaces,
            manage cohorts, and benchmark curricula.
          </p>
          <button
            onClick={() => setShowCreateOrg(true)}
            className="px-5 py-2.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium transition"
          >
            Create Your First Institution
          </button>
        </GlassEffect>
      ) : (
        <div className="flex flex-col gap-6">
          {activeTab === "overview" && <OverviewTab org={activeOrg} />}
          {activeTab === "cohorts" && <CohortsTab org={activeOrg} />}
          {activeTab === "curriculum" && <CurriculumTab org={activeOrg} />}
          {activeTab === "market-gap" && <MarketGapTab org={activeOrg} />}
          {activeTab === "cohort-skills" && <CohortHeatmapTab org={activeOrg} />}
          {activeTab === "advisor" && <AdvisorTab org={activeOrg} />}
          {activeTab === "templates" && <TemplatesTab org={activeOrg} />}
          {activeTab === "outcomes" && <OutcomesTab org={activeOrg} />}
          {activeTab === "reports" && <ReportsTab org={activeOrg} />}
        </div>
      )}

      {/* Create Institution Modal */}
      {showCreateOrg && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
          <GlassEffect className="w-full max-w-md p-6 rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
            <h2 className="text-lg font-bold text-white mb-4">Register New Institution</h2>
            <form onSubmit={handleCreateOrg} className="flex flex-col gap-4 text-sm">
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Institution Name</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Apex Institute of Technology"
                  value={newOrgName}
                  onChange={(e) => setNewOrgName(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Organization Type</label>
                <select
                  value={newOrgType}
                  onChange={(e) => setNewOrgType(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                >
                  <option value="university">University</option>
                  <option value="college">College</option>
                  <option value="training_center">Training Center / Academy</option>
                  <option value="department">Academic Department</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Official Contact Email</label>
                <input
                  type="email"
                  required
                  placeholder="admin@institution.edu"
                  value={newOrgEmail}
                  onChange={(e) => setNewOrgEmail(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-300 mb-1">Website URL (Optional)</label>
                <input
                  type="url"
                  placeholder="https://institution.edu"
                  value={newOrgWebsite}
                  onChange={(e) => setNewOrgWebsite(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
              <div className="flex justify-end gap-3 mt-4">
                <button
                  type="button"
                  onClick={() => setShowCreateOrg(false)}
                  className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-medium"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium"
                >
                  Create Organization
                </button>
              </div>
            </form>
          </GlassEffect>
        </div>
      )}
    </div>
  );
}

// ============================================================================
// TAB 1: OVERVIEW & ACADEMIC STRUCTURE
// ============================================================================
function OverviewTab({ org }: { org: Organization }) {
  const [departments, setDepartments] = useState<Department[]>([]);
  const [programs, setPrograms] = useState<AcademicProgram[]>([]);
  const [members, setMembers] = useState<OrgMembership[]>([]);
  const [loading, setLoading] = useState(true);

  // Modals
  const [showDeptModal, setShowDeptModal] = useState(false);
  const [deptName, setDeptName] = useState("");
  const [deptCode, setDeptCode] = useState("");
  const [showInviteModal, setShowInviteModal] = useState(false);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<InstitutionalRole>("career_advisor");

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [depts, progs, mems] = await Promise.all([
        InstitutionalApi.listDepartments(org.id),
        InstitutionalApi.listPrograms(org.id),
        InstitutionalApi.listMembers(org.id),
      ]);
      setDepartments(depts);
      setPrograms(progs);
      setMembers(mems);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  }, [org.id]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleCreateDept = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await InstitutionalApi.createDepartment(org.id, { name: deptName, code: deptCode });
      setShowDeptModal(false);
      setDeptName("");
      setDeptCode("");
      await loadData();
    } catch (err: unknown) {
      alert(getErrorMessage(err, "Failed to create department"));
    }
  };

  const handleInvite = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await InstitutionalApi.inviteMember(org.id, { email: inviteEmail, role: inviteRole });
      setShowInviteModal(false);
      setInviteEmail("");
      await loadData();
    } catch (err: unknown) {
      alert(getErrorMessage(err, "Failed to invite member"));
    }
  };

  return (
    <div className="flex flex-col gap-6">
      {/* Top Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Metric label="DEPARTMENTS" value={departments.length} detail="Academic Divisions" />
        <Metric label="PROGRAMS" value={programs.length} detail="Degree & Certificate Tracks" />
        <Metric label="STAFF & ADVISORS" value={members.length} detail="Authorized Institutional Members" />
        <Metric label="TENANT ISOLATION" value="PostgreSQL RLS" detail={`Tenant ID: ${org.tenant_id.slice(0, 8)}...`} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Academic Departments */}
        <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <Building2 className="w-5 h-5 text-indigo-400" />
                <h3 className="text-base font-semibold text-white">Academic Departments</h3>
              </div>
              <button
                onClick={() => setShowDeptModal(true)}
                className="px-3 py-1.5 rounded-lg bg-indigo-600/80 hover:bg-indigo-600 text-white text-xs font-medium flex items-center gap-1.5"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Add Department</span>
              </button>
            </div>

            {loading ? (
              <p className="text-xs text-slate-400">Loading departments...</p>
            ) : departments.length === 0 ? (
              <div className="p-8 text-center border border-dashed border-slate-800 rounded-xl text-slate-400 text-xs">
                No departments established. Click &quot;Add Department&quot; to create one.
              </div>
            ) : (
              <div className="divide-y divide-slate-800/80">
                {departments.map((d) => (
                  <div key={d.id} className="py-3 flex items-center justify-between">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-slate-200 text-sm">{d.name}</span>
                        <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-slate-800 text-slate-300">
                          {d.code}
                        </span>
                      </div>
                      <p className="text-xs text-slate-400 mt-0.5">{d.description || "No description provided."}</p>
                    </div>
                    <span className="text-xs text-slate-500">
                      {programs.filter((p) => p.department_id === d.id).length} Programs
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </GlassEffect>

        {/* Staff & Advisor Roster */}
        <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <Users className="w-5 h-5 text-indigo-400" />
                <h3 className="text-base font-semibold text-white">Institutional Staff & RBAC</h3>
              </div>
              <button
                onClick={() => setShowInviteModal(true)}
                className="px-3 py-1.5 rounded-lg bg-indigo-600/80 hover:bg-indigo-600 text-white text-xs font-medium flex items-center gap-1.5"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>Invite Member</span>
              </button>
            </div>

            {loading ? (
              <p className="text-xs text-slate-400">Loading members...</p>
            ) : (
              <div className="divide-y divide-slate-800/80">
                {members.map((m) => (
                  <div key={m.id} className="py-3 flex items-center justify-between">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-slate-200 text-sm">
                          {m.full_name || m.email || m.user_id.slice(0, 8)}
                        </span>
                        <span className="px-2 py-0.5 rounded text-[10px] font-medium border border-indigo-500/30 bg-indigo-950/40 text-indigo-300">
                          {m.role}
                        </span>
                      </div>
                      <p className="text-xs text-slate-400 mt-0.5">
                        {m.department || "Organization-wide"} • {m.title || "Institutional Staff"}
                      </p>
                    </div>
                    <span className="text-xs text-emerald-400 font-mono">Active</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </GlassEffect>
      </div>

      {/* Add Dept Modal */}
      {showDeptModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
          <GlassEffect className="w-full max-w-sm p-6 rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
            <h3 className="text-base font-bold text-white mb-4">Add Department</h3>
            <form onSubmit={handleCreateDept} className="flex flex-col gap-3 text-xs">
              <div>
                <label className="block text-slate-300 mb-1">Department Name</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Department of Computer Science"
                  value={deptName}
                  onChange={(e) => setDeptName(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded px-3 py-2 text-slate-200"
                />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Department Code</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. CS"
                  value={deptCode}
                  onChange={(e) => setDeptCode(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded px-3 py-2 text-slate-200 uppercase"
                />
              </div>
              <div className="flex justify-end gap-2 mt-3">
                <button
                  type="button"
                  onClick={() => setShowDeptModal(false)}
                  className="px-3 py-1.5 bg-slate-800 rounded text-slate-300"
                >
                  Cancel
                </button>
                <button type="submit" className="px-3 py-1.5 bg-indigo-600 rounded text-white font-medium">
                  Save Department
                </button>
              </div>
            </form>
          </GlassEffect>
        </div>
      )}

      {/* Invite Member Modal */}
      {showInviteModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
          <GlassEffect className="w-full max-w-sm p-6 rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
            <h3 className="text-base font-bold text-white mb-4">Invite Institutional Member</h3>
            <form onSubmit={handleInvite} className="flex flex-col gap-3 text-xs">
              <div>
                <label className="block text-slate-300 mb-1">User Email</label>
                <input
                  type="email"
                  required
                  placeholder="advisor@institution.edu"
                  value={inviteEmail}
                  onChange={(e) => setInviteEmail(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded px-3 py-2 text-slate-200"
                />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Role Assignment</label>
                <select
                  value={inviteRole}
                  onChange={(e) => setInviteRole(e.target.value as InstitutionalRole)}
                  className="w-full bg-slate-800 border border-slate-700 rounded px-3 py-2 text-slate-200"
                >
                  <option value="career_advisor">Career Advisor (Notes & Student Guidance)</option>
                  <option value="faculty">Faculty Member (Curriculum & Syllabus Mappings)</option>
                  <option value="inst_analyst">Institutional Analyst (Reports & Benchmarks)</option>
                  <option value="placement_officer">Placement Officer (Outcome Intelligence)</option>
                  <option value="inst_admin">Institutional Admin (Full Cohort & User Management)</option>
                </select>
              </div>
              <div className="flex justify-end gap-2 mt-3">
                <button
                  type="button"
                  onClick={() => setShowInviteModal(false)}
                  className="px-3 py-1.5 bg-slate-800 rounded text-slate-300"
                >
                  Cancel
                </button>
                <button type="submit" className="px-3 py-1.5 bg-indigo-600 rounded text-white font-medium">
                  Send Invitation
                </button>
              </div>
            </form>
          </GlassEffect>
        </div>
      )}
    </div>
  );
}

// ============================================================================
// TAB 2: COHORTS & STUDENT ONBOARDING (CSV)
// ============================================================================
function CohortsTab({ org }: { org: Organization }) {
  const [cohorts, setCohorts] = useState<Cohort[]>([]);
  const [programs, setPrograms] = useState<AcademicProgram[]>([]);
  const [selectedCohortId, setSelectedCohortId] = useState<string>("");
  const [students, setStudents] = useState<CohortStudent[]>([]);
  const [loading, setLoading] = useState(true);

  // New Cohort
  const [showCohortModal, setShowCohortModal] = useState(false);
  const [cohortProgId, setCohortProgId] = useState("");
  const [cohortName, setCohortName] = useState("");
  const [cohortYear, setCohortYear] = useState(2026);

  // Single Student Add
  const [studentEmail, setStudentEmail] = useState("");
  const [studentIdentifier, setStudentIdentifier] = useState("");

  // CSV File
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [uploadResult, setUploadResult] = useState<{ imported_count: number; errors_count: number } | null>(null);
  const [uploading, setUploading] = useState(false);

  const loadCohortsAndProgs = useCallback(async () => {
    setLoading(true);
    try {
      const [cList, pList] = await Promise.all([
        InstitutionalApi.listCohorts(org.id),
        InstitutionalApi.listPrograms(org.id),
      ]);
      setCohorts(cList);
      setPrograms(pList);
      if (cList.length > 0 && !selectedCohortId) {
        setSelectedCohortId(cList[0]?.id ?? "");
      }
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  }, [org.id, selectedCohortId]);

  const loadStudents = useCallback(async () => {
    if (!selectedCohortId) return;
    try {
      const s = await InstitutionalApi.listCohortStudents(org.id, selectedCohortId);
      setStudents(s);
    } catch (err) {
      console.error(err);
    }
  }, [org.id, selectedCohortId]);

  useEffect(() => {
    loadCohortsAndProgs();
  }, [loadCohortsAndProgs]);

  useEffect(() => {
    loadStudents();
  }, [loadStudents]);

  const handleCreateCohort = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const c = await InstitutionalApi.createCohort(org.id, {
        program_id: cohortProgId,
        name: cohortName,
        enrollment_year: cohortYear,
      });
      setShowCohortModal(false);
      setCohortName("");
      await loadCohortsAndProgs();
      setSelectedCohortId(c.id);
    } catch (err: unknown) {
      alert(getErrorMessage(err, "Failed to create cohort"));
    }
  };

  const handleAddStudent = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedCohortId) return;
    try {
      await InstitutionalApi.addStudentToCohort(org.id, selectedCohortId, {
        email: studentEmail,
        student_identifier: studentIdentifier || undefined,
      });
      setStudentEmail("");
      setStudentIdentifier("");
      await loadStudents();
    } catch (err: unknown) {
      alert(getErrorMessage(err, "Failed to enroll student"));
    }
  };

  const handleCsvUpload = async (e: FormEvent) => {
    e.preventDefault();
    if (!csvFile || !selectedCohortId) return;
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", csvFile);
      fd.append("cohort_id", selectedCohortId);
      const res = await InstitutionalApi.importStudentsCsv(org.id, fd);
      setUploadResult(res);
      setCsvFile(null);
      await loadStudents();
    } catch (err: unknown) {
      alert(getErrorMessage(err, "CSV import failed"));
    } finally {
      setUploading(false);
    }
  };

  const activeCohort = cohorts.find((c) => c.id === selectedCohortId);

  return (
    <div className="flex flex-col gap-6">
      {/* Top Header: Select Cohort / New Cohort */}
      <GlassEffect className="p-4 rounded-xl border border-slate-800 bg-slate-900/60 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <label className="text-xs font-semibold text-slate-300">Active Cohort:</label>
          <select
            value={selectedCohortId}
            onChange={(e) => setSelectedCohortId(e.target.value)}
            className="bg-slate-800 border border-slate-700 text-slate-200 text-xs rounded-lg px-3 py-1.5 focus:ring-1 focus:ring-indigo-500"
          >
            {cohorts.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.enrollment_year})
              </option>
            ))}
          </select>
        </div>

        <button
          onClick={() => setShowCohortModal(true)}
          className="px-3.5 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium flex items-center gap-1.5 shadow"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>New Cohort</span>
        </button>
      </GlassEffect>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left 2 Cols: Enrolled Students */}
        <div className="lg:col-span-2 flex flex-col gap-4">
          <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h3 className="text-base font-semibold text-white">
                  Cohort Roster: {activeCohort?.name || "Select Cohort"}
                </h3>
                <p className="text-xs text-slate-400">
                  {students.length} students enrolled in this academic group.
                </p>
              </div>
            </div>

            {loading ? (
              <div className="p-8 text-center text-slate-400 text-xs">Loading cohort roster...</div>
            ) : students.length === 0 ? (
              <div className="p-10 text-center border border-dashed border-slate-800 rounded-xl text-slate-400 text-xs">
                No students enrolled in this cohort yet. Use the onboarding panel to import students.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs text-slate-300">
                  <thead className="bg-slate-800/60 text-slate-400 uppercase font-mono text-[10px]">
                    <tr>
                      <th className="p-2.5 rounded-l">Student ID</th>
                      <th className="p-2.5">Candidate / Email</th>
                      <th className="p-2.5">Status</th>
                      <th className="p-2.5 rounded-r">Consent</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800">
                    {students.map((s) => (
                      <tr key={s.id} className="hover:bg-slate-800/40">
                        <td className="p-2.5 font-mono text-slate-300">
                          {s.student_identifier || s.id.slice(0, 8)}
                        </td>
                        <td className="p-2.5">
                          <div className="font-semibold text-white">{s.full_name || "Enrolled Student"}</div>
                          <div className="text-slate-400 text-[11px]">{s.email || s.user_id}</div>
                        </td>
                        <td className="p-2.5 font-mono text-indigo-300">{s.status}</td>
                        <td className="p-2.5">
                          <span className="px-2 py-0.5 rounded text-[10px] font-medium bg-emerald-950/60 text-emerald-400 border border-emerald-500/30">
                            Active
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </GlassEffect>
        </div>

        {/* Right 1 Col: Onboarding Options */}
        <div className="flex flex-col gap-6">
          {/* CSV Bulk Import */}
          <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60">
            <div className="flex items-center gap-2 mb-2">
              <Upload className="w-4 h-4 text-indigo-400" />
              <h4 className="text-sm font-semibold text-white">Bulk CSV Student Onboarding</h4>
            </div>
            <p className="text-xs text-slate-400 mb-4">
              Upload an RFC-4180 CSV with columns: <code>email,student_identifier,full_name</code>.
            </p>

            <form onSubmit={handleCsvUpload} className="flex flex-col gap-3">
              <input
                type="file"
                accept=".csv"
                onChange={(e) => setCsvFile(e.target.files?.[0] ?? null)}
                className="text-xs text-slate-300 file:mr-2 file:py-1.5 file:px-3 file:rounded file:border-0 file:text-xs file:font-medium file:bg-slate-800 file:text-slate-200 hover:file:bg-slate-700"
              />
              <button
                type="submit"
                disabled={!csvFile || uploading}
                className="w-full py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-xs font-medium flex items-center justify-center gap-1.5 transition"
              >
                {uploading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Upload className="w-3.5 h-3.5" />}
                <span>Import CSV</span>
              </button>
            </form>

            {uploadResult && (
              <div className="mt-3 p-2.5 rounded bg-emerald-950/50 border border-emerald-500/30 text-emerald-300 text-[11px]">
                Imported: {uploadResult.imported_count} | Errors: {uploadResult.errors_count}
              </div>
            )}
          </GlassEffect>

          {/* Individual Add */}
          <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60">
            <h4 className="text-sm font-semibold text-white mb-2">Manual Student Enrollment</h4>
            <form onSubmit={handleAddStudent} className="flex flex-col gap-3 text-xs">
              <div>
                <label className="block text-slate-400 mb-1">Student Email</label>
                <input
                  type="email"
                  required
                  placeholder="student@institution.edu"
                  value={studentEmail}
                  onChange={(e) => setStudentEmail(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded px-2.5 py-1.5 text-slate-200"
                />
              </div>
              <div>
                <label className="block text-slate-400 mb-1">Student Identifier (Roll No / ID)</label>
                <input
                  type="text"
                  placeholder="CS-2026-042"
                  value={studentIdentifier}
                  onChange={(e) => setStudentIdentifier(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded px-2.5 py-1.5 text-slate-200"
                />
              </div>
              <button
                type="submit"
                className="mt-1 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 font-medium"
              >
                Enroll Student
              </button>
            </form>
          </GlassEffect>
        </div>
      </div>

      {/* New Cohort Modal */}
      {showCohortModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
          <GlassEffect className="w-full max-w-sm p-6 rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
            <h3 className="text-base font-bold text-white mb-4">Establish Academic Cohort</h3>
            <form onSubmit={handleCreateCohort} className="flex flex-col gap-3 text-xs">
              <div>
                <label className="block text-slate-300 mb-1">Academic Program</label>
                <select
                  required
                  value={cohortProgId}
                  onChange={(e) => setCohortProgId(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded px-2.5 py-2 text-slate-200"
                >
                  <option value="">Select Degree Program...</option>
                  {programs.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} ({p.code})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Cohort Name</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. B.S. CS Class of 2026"
                  value={cohortName}
                  onChange={(e) => setCohortName(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded px-2.5 py-2 text-slate-200"
                />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Enrollment Year</label>
                <input
                  type="number"
                  required
                  value={cohortYear}
                  onChange={(e) => setCohortYear(Number(e.target.value))}
                  className="w-full bg-slate-800 border border-slate-700 rounded px-2.5 py-2 text-slate-200"
                />
              </div>
              <div className="flex justify-end gap-2 mt-3">
                <button
                  type="button"
                  onClick={() => setShowCohortModal(false)}
                  className="px-3 py-1.5 bg-slate-800 rounded text-slate-300"
                >
                  Cancel
                </button>
                <button type="submit" className="px-3 py-1.5 bg-indigo-600 rounded text-white font-medium">
                  Create Cohort
                </button>
              </div>
            </form>
          </GlassEffect>
        </div>
      )}
    </div>
  );
}

// ============================================================================
// TAB 3: CURRICULUM INTELLIGENCE & SYLLABUS AI EXTRACTION
// ============================================================================
function CurriculumTab({ org }: { org: Organization }) {
  const [programs, setPrograms] = useState<AcademicProgram[]>([]);
  const [selectedProgId, setSelectedProgId] = useState<string>("");
  const [courses, setCourses] = useState<Course[]>([]);
  const [selectedCourse, setSelectedCourse] = useState<Course | null>(null);
  const [mappings, setMappings] = useState<CourseSkillMapping[]>([]);
  const [coverage, setCoverage] = useState<ProgramCurriculumCoverage | null>(null);
  const [loading, setLoading] = useState(true);

  // AI Extraction state
  const [syllabusInput, setSyllabusInput] = useState("");
  const [extracting, setExtracting] = useState(false);

  // New Course Modal
  const [showCourseModal, setShowCourseModal] = useState(false);
  const [courseCode, setCourseCode] = useState("");
  const [courseName, setCourseName] = useState("");
  const [courseCredits, setCourseCredits] = useState(4.0);
  const [courseDesc, setCourseDesc] = useState("");

  const loadInitial = useCallback(async () => {
    setLoading(true);
    try {
      const progs = await InstitutionalApi.listPrograms(org.id);
      setPrograms(progs);
      if (progs.length > 0 && !selectedProgId) {
        setSelectedProgId(progs[0]?.id ?? "");
      }
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  }, [org.id, selectedProgId]);

  const loadCoursesAndCoverage = useCallback(async () => {
    if (!selectedProgId) return;
    try {
      const [cList, cov] = await Promise.all([
        InstitutionalApi.listCourses(org.id, selectedProgId),
        InstitutionalApi.getProgramCurriculumCoverage(org.id, selectedProgId),
      ]);
      setCourses(cList);
      setCoverage(cov);
      if (cList.length > 0 && !selectedCourse) {
        setSelectedCourse(cList[0] ?? null);
      }
    } catch (err) {
      console.error(err);
    }
  }, [org.id, selectedProgId, selectedCourse]);

  const loadCourseMappings = useCallback(async () => {
    if (!selectedCourse) return;
    try {
      const m = await InstitutionalApi.listCourseMappings(org.id, selectedCourse.id);
      setMappings(m);
      setSyllabusInput(selectedCourse.syllabus_text || selectedCourse.description || "");
    } catch (err) {
      console.error(err);
    }
  }, [org.id, selectedCourse]);

  useEffect(() => {
    loadInitial();
  }, [loadInitial]);

  useEffect(() => {
    loadCoursesAndCoverage();
  }, [loadCoursesAndCoverage]);

  useEffect(() => {
    loadCourseMappings();
  }, [loadCourseMappings]);

  const handleCreateCourse = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedProgId) return;
    try {
      const c = await InstitutionalApi.createCourse(org.id, selectedProgId, {
        course_code: courseCode,
        course_name: courseName,
        credits: courseCredits,
        description: courseDesc,
      });
      setShowCourseModal(false);
      setCourseCode("");
      setCourseName("");
      setCourseDesc("");
      await loadCoursesAndCoverage();
      setSelectedCourse(c);
    } catch (err: unknown) {
      alert(getErrorMessage(err, "Failed to create course"));
    }
  };

  const handleExtractSkills = async () => {
    if (!selectedCourse || !syllabusInput.trim()) return;
    setExtracting(true);
    try {
      await InstitutionalApi.extractSkillsFromCourse(org.id, selectedCourse.id, syllabusInput);
      await loadCourseMappings();
      await loadCoursesAndCoverage();
    } catch (err: unknown) {
      alert(getErrorMessage(err, "Skill extraction failed"));
    } finally {
      setExtracting(false);
    }
  };

  const handleReviewMapping = async (mappingId: string, status: "approved" | "rejected") => {
    if (!selectedCourse) return;
    try {
      await InstitutionalApi.reviewCourseMapping(org.id, selectedCourse.id, mappingId, {
        review_status: status,
      });
      await loadCourseMappings();
      await loadCoursesAndCoverage();
    } catch (err: unknown) {
      alert(getErrorMessage(err, "Failed to update review status"));
    }
  };

  return (
    <div className="flex flex-col gap-6">
      {/* Top Selector & Coverage Summary */}
      <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-4">
          <div>
            <label className="text-xs font-semibold text-slate-300 mr-2">Target Academic Program:</label>
            <select
              value={selectedProgId}
              onChange={(e) => setSelectedProgId(e.target.value)}
              className="bg-slate-800 border border-slate-700 text-slate-200 text-xs rounded-lg px-3 py-1.5 focus:ring-1 focus:ring-indigo-500"
            >
              {programs.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.code})
                </option>
              ))}
            </select>
          </div>

          <button
            onClick={() => setShowCourseModal(true)}
            className="px-3.5 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium flex items-center gap-1.5 shadow"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Add Course</span>
          </button>
        </div>

        {coverage && (
          <div className="p-4 rounded-xl bg-slate-800/50 border border-slate-700/60 flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div>
              <div className="text-xs text-slate-400">PROGRAM TAXONOMY COVERAGE</div>
              <div className="text-2xl font-bold text-white mt-0.5">
                {coverage.overall_coverage_pct}%
                <span className="text-xs text-slate-400 font-normal ml-2">
                  ({coverage.unique_canonical_skills_count} canonical skills covered across {coverage.total_courses} courses)
                </span>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-xs text-emerald-400 font-semibold">
                {coverage.total_approved_skills} Approved Mappings
              </span>
            </div>
          </div>
        )}
      </GlassEffect>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Course Catalog (1 Col) */}
        <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60">
          <h3 className="text-sm font-semibold text-white mb-3">Course Catalog</h3>
          {loading ? (
            <div className="p-6 text-center text-slate-400 text-xs">Loading course catalog...</div>
          ) : courses.length === 0 ? (
            <div className="p-6 text-center border border-dashed border-slate-800 rounded-xl text-slate-400 text-xs">
              No courses registered in this program.
            </div>
          ) : (
            <div className="flex flex-col gap-2">
              {courses.map((c) => {
                const isSelected = selectedCourse?.id === c.id;
                return (
                  <button
                    key={c.id}
                    onClick={() => setSelectedCourse(c)}
                    className={`p-3 rounded-xl text-left border transition ${
                      isSelected
                        ? "bg-indigo-950/60 border-indigo-500/60 text-white"
                        : "bg-slate-800/40 border-slate-800 text-slate-300 hover:bg-slate-800"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-xs font-bold text-indigo-300">{c.course_code}</span>
                      <span className="text-[10px] text-slate-400">{c.credits} Credits</span>
                    </div>
                    <div className="font-medium text-xs text-slate-100 mt-1 line-clamp-1">{c.course_name}</div>
                  </button>
                );
              })}
            </div>
          )}
        </GlassEffect>

        {/* Course Details, AI Extraction & Human Review (2 Cols) */}
        <div className="lg:col-span-2 flex flex-col gap-6">
          {selectedCourse ? (
            <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-sm font-bold text-indigo-300">{selectedCourse.course_code}</span>
                    <h3 className="text-base font-bold text-white">{selectedCourse.course_name}</h3>
                  </div>
                  <p className="text-xs text-slate-400 mt-0.5">{selectedCourse.description}</p>
                </div>
              </div>

              {/* AI Syllabus Extraction Form */}
              <div className="p-4 rounded-xl bg-slate-800/40 border border-slate-800 mb-6">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-semibold text-slate-200 flex items-center gap-1.5">
                    <Sparkles className="w-3.5 h-3.5 text-indigo-400" />
                    Syllabus Text / Learning Objectives
                  </span>
                  <button
                    onClick={handleExtractSkills}
                    disabled={extracting || !syllabusInput.trim()}
                    className="px-3 py-1 rounded bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-xs font-medium flex items-center gap-1.5 transition"
                  >
                    {extracting ? <RefreshCw className="w-3 h-3 animate-spin" /> : <Sparkles className="w-3 h-3" />}
                    <span>Run AI Skill Extraction</span>
                  </button>
                </div>
                <textarea
                  rows={4}
                  value={syllabusInput}
                  onChange={(e) => setSyllabusInput(e.target.value)}
                  placeholder="Paste official course syllabus, lab modules, topics or textbook chapters..."
                  className="w-full bg-slate-900/80 border border-slate-700 rounded-lg p-2.5 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-indigo-500"
                />
              </div>

              {/* Mapped Skills (Human-in-the-Loop Review) */}
              <div>
                <h4 className="text-xs font-semibold text-slate-300 uppercase tracking-wider mb-3">
                  Syllabus Skill Mappings ({mappings.length})
                </h4>

                {mappings.length === 0 ? (
                  <div className="p-6 text-center border border-dashed border-slate-800 rounded-xl text-slate-400 text-xs">
                    No skills mapped yet. Paste a syllabus above and run AI extraction.
                  </div>
                ) : (
                  <div className="divide-y divide-slate-800">
                    {mappings.map((m) => (
                      <div key={m.id} className="py-3 flex items-center justify-between gap-4">
                        <div className="flex-1">
                          <div className="flex items-center gap-2">
                            <span className="font-semibold text-slate-200 text-xs">{m.skill_name}</span>
                            <span className="font-mono text-[10px] text-slate-400">({m.canonical_skill_id})</span>
                            <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-300">
                              Confidence: {Math.round(m.extraction_confidence * 100)}%
                            </span>
                            <span
                              className={`text-[10px] px-2 py-0.5 rounded font-medium ${
                                m.review_status === "approved"
                                  ? "bg-emerald-950/60 text-emerald-400 border border-emerald-500/30"
                                  : m.review_status === "rejected"
                                  ? "bg-red-950/60 text-red-400 border border-red-500/30"
                                  : "bg-amber-950/60 text-amber-400 border border-amber-500/30"
                              }`}
                            >
                              {m.review_status.toUpperCase()}
                            </span>
                          </div>
                          {m.evidence_snippet && (
                            <p className="text-[11px] text-slate-400 mt-1 italic">
                              &ldquo;{m.evidence_snippet}&rdquo;
                            </p>
                          )}
                        </div>

                        <div className="flex items-center gap-2">
                          <button
                            onClick={() => handleReviewMapping(m.id, "approved")}
                            className="p-1.5 rounded bg-emerald-900/40 hover:bg-emerald-800/60 text-emerald-300"
                            title="Approve Skill Mapping"
                          >
                            <Check className="w-3.5 h-3.5" />
                          </button>
                          <button
                            onClick={() => handleReviewMapping(m.id, "rejected")}
                            className="p-1.5 rounded bg-red-900/40 hover:bg-red-800/60 text-red-300"
                            title="Reject Skill Mapping"
                          >
                            <XCircle className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </GlassEffect>
          ) : (
            <GlassEffect className="p-12 text-center rounded-2xl border border-slate-800 bg-slate-900/60 text-slate-400 text-xs">
              Select a course on the left to inspect syllabus mappings.
            </GlassEffect>
          )}
        </div>
      </div>

      {/* Add Course Modal */}
      {showCourseModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
          <GlassEffect className="w-full max-w-md p-6 rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
            <h3 className="text-base font-bold text-white mb-4">Add Academic Course</h3>
            <form onSubmit={handleCreateCourse} className="flex flex-col gap-3 text-xs">
              <div>
                <label className="block text-slate-300 mb-1">Course Code</label>
                <input
                  type="text"
                  required
                  placeholder="CS-301"
                  value={courseCode}
                  onChange={(e) => setCourseCode(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded px-3 py-2 text-slate-200 uppercase"
                />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Course Name</label>
                <input
                  type="text"
                  required
                  placeholder="Distributed Systems & Cloud Computing"
                  value={courseName}
                  onChange={(e) => setCourseName(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded px-3 py-2 text-slate-200"
                />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Credits</label>
                <input
                  type="number"
                  step="0.5"
                  required
                  value={courseCredits}
                  onChange={(e) => setCourseCredits(Number(e.target.value))}
                  className="w-full bg-slate-800 border border-slate-700 rounded px-3 py-2 text-slate-200"
                />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Description</label>
                <textarea
                  rows={3}
                  value={courseDesc}
                  onChange={(e) => setCourseDesc(e.target.value)}
                  placeholder="Course overview and prerequisites..."
                  className="w-full bg-slate-800 border border-slate-700 rounded px-3 py-2 text-slate-200"
                />
              </div>
              <div className="flex justify-end gap-2 mt-3">
                <button
                  type="button"
                  onClick={() => setShowCourseModal(false)}
                  className="px-3 py-1.5 bg-slate-800 rounded text-slate-300"
                >
                  Cancel
                </button>
                <button type="submit" className="px-3 py-1.5 bg-indigo-600 rounded text-white font-medium">
                  Save Course
                </button>
              </div>
            </form>
          </GlassEffect>
        </div>
      )}
    </div>
  );
}

// ============================================================================
// TAB 4: CURRICULUM-TO-MARKET GAP ANALYZER (TASK F)
// ============================================================================
function MarketGapTab({ org }: { org: Organization }) {
  const [programs, setPrograms] = useState<AcademicProgram[]>([]);
  const [selectedProgId, setSelectedProgId] = useState<string>("");
  const [targetRole, setTargetRole] = useState("Software Engineer");
  const [analysis, setAnalysis] = useState<MarketGapAnalysis | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    InstitutionalApi.listPrograms(org.id).then((p) => {
      setPrograms(p);
      if (p.length > 0) setSelectedProgId(p[0]?.id ?? "");
    });
  }, [org.id]);

  const runAnalysis = async () => {
    if (!selectedProgId) return;
    setLoading(true);
    try {
      const res = await InstitutionalApi.analyzeCurriculumMarketGap(org.id, selectedProgId, {
        target_role: targetRole,
      });
      setAnalysis(res);
    } catch (err: unknown) {
      alert(getErrorMessage(err, "Market gap analysis failed"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      {/* Configuration Bar */}
      <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60">
        <h3 className="text-base font-semibold text-white mb-2">Curriculum-to-Market Gap Analyzer</h3>
        <p className="text-xs text-slate-400 mb-4">
          Empirically benchmark your academic program against live job descriptions stored in the database.
          Identifies critical missing skills, foundational prerequisites, and curriculum surplus without speculative scoring.
        </p>

        <div className="flex flex-wrap items-center gap-4">
          <div>
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">Degree Program</label>
            <select
              value={selectedProgId}
              onChange={(e) => setSelectedProgId(e.target.value)}
              className="bg-slate-800 border border-slate-700 text-slate-200 text-xs rounded-lg px-3 py-2"
            >
              {programs.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.code})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">Target Market Role</label>
            <input
              type="text"
              value={targetRole}
              onChange={(e) => setTargetRole(e.target.value)}
              placeholder="e.g. Cloud Engineer, DevOps"
              className="bg-slate-800 border border-slate-700 text-slate-200 text-xs rounded-lg px-3 py-2 w-64"
            />
          </div>

          <button
            onClick={runAnalysis}
            disabled={loading}
            className="mt-5 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-xs font-semibold flex items-center gap-2 shadow"
          >
            {loading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <TrendingUp className="w-3.5 h-3.5" />}
            <span>Benchmark Market Alignment</span>
          </button>
        </div>
      </GlassEffect>

      {/* Analysis Results */}
      {analysis && (
        <div className="flex flex-col gap-6">
          {/* Key Metrics */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <Metric
              label="MARKET ALIGNMENT SCORE"
              value={`${analysis.market_alignment_score ?? analysis.alignment_pct}%`}
              detail={`Based on ${analysis.sample_jobs_analyzed} active market jobs`}
            />
            <Metric
              label="CRITICAL GAPS"
              value={analysis.critical_gaps.length}
              detail="Required skills absent in syllabus"
            />
            <Metric
              label="IMPORTANT GAPS"
              value={analysis.important_gaps.length}
              detail="Strongly preferred competencies"
            />
            <Metric
              label="CURRICULUM SURPLUS"
              value={analysis.curriculum_surplus.length}
              detail="Advanced/Niche covered topics"
            />
          </div>

          {/* Gaps Breakdown */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Critical & Important Gaps */}
            <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60">
              <h4 className="text-sm font-semibold text-red-400 flex items-center gap-2 mb-3">
                <AlertTriangle className="w-4 h-4" />
                Critical Curriculum Gaps ({analysis.critical_gaps.length})
              </h4>
              <p className="text-xs text-slate-400 mb-4">
                These skills appear frequently in required qualifications for <strong>{analysis.target_role}</strong> but
                have zero approved mappings in your program syllabus.
              </p>

              {analysis.critical_gaps.length === 0 ? (
                <div className="p-4 rounded-xl bg-emerald-950/30 border border-emerald-500/30 text-emerald-300 text-xs">
                  Zero critical gaps detected! Your curriculum covers all baseline market requirements for this role.
                </div>
              ) : (
                <div className="divide-y divide-slate-800">
                  {analysis.critical_gaps.map((g) => (
                    <div key={g.canonical_skill_id} className="py-2.5 flex items-center justify-between text-xs">
                      <div>
                        <span className="font-semibold text-slate-200">{g.skill_name}</span>
                        <span className="text-slate-500 font-mono text-[10px] ml-2">({g.category})</span>
                      </div>
                      <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-red-950 text-red-300 border border-red-500/30">
                        {Math.round(g.market_demand_frequency * 100)}% Job Demand
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </GlassEffect>

            {/* Recommendations & Action Items */}
            <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60">
              <h4 className="text-sm font-semibold text-indigo-300 flex items-center gap-2 mb-3">
                <Sparkles className="w-4 h-4" />
                Actionable Institutional Recommendations
              </h4>
              <div className="flex flex-col gap-3">
                {analysis.actionable_recommendations.map((rec, idx) => (
                  <div key={idx} className="p-3 rounded-xl bg-slate-800/40 border border-slate-800 text-xs text-slate-300 flex items-start gap-2.5">
                    <ChevronRight className="w-4 h-4 text-indigo-400 shrink-0 mt-0.5" />
                    <span>{rec}</span>
                  </div>
                ))}
              </div>

              <div className="mt-6 p-3 rounded-lg bg-slate-800/20 border border-slate-700/40 text-[11px] text-slate-400 italic">
                {analysis.methodological_disclaimer}
              </div>
            </GlassEffect>
          </div>
        </div>
      )}
    </div>
  );
}

// ============================================================================
// TAB 5: PRIVACY-PRESERVING COHORT SKILL HEATMAP (TASK G)
// ============================================================================
function CohortHeatmapTab({ org }: { org: Organization }) {
  const [heatmap, setHeatmap] = useState<CohortHeatmap | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    InstitutionalApi.getCohortSkillHeatmap(org.id)
      .then(setHeatmap)
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [org.id]);

  return (
    <div className="flex flex-col gap-6">
      <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60">
        <div className="flex items-center gap-2 mb-2">
          <Shield className="w-5 h-5 text-indigo-400" />
          <h3 className="text-base font-semibold text-white">Cross-Cohort Skill Distribution Heatmap</h3>
        </div>
        <p className="text-xs text-slate-400 max-w-3xl">
          Visualizes aggregate competency prevalence across authorized student cohorts. To protect candidate anonymity,
          strict <strong>Small-Cell Suppression (&lt; 5 students)</strong> is enforced on all cells.
        </p>
      </GlassEffect>

      {loading ? (
        <div className="p-12 text-center text-slate-400 text-xs">Loading privacy-preserving heatmap...</div>
      ) : !heatmap || heatmap.matrix.length === 0 ? (
        <GlassEffect className="p-10 text-center rounded-2xl border border-slate-800 bg-slate-900/60 text-slate-400 text-xs">
          Insufficient cohort data or consented student sample sizes. At least 10 consented students per cohort are
          required to generate distribution heatmaps.
        </GlassEffect>
      ) : (
        <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60 overflow-x-auto">
          <table className="w-full text-left text-xs text-slate-300">
            <thead className="bg-slate-800/80 text-slate-400 text-[11px]">
              <tr>
                <th className="p-3 rounded-l">Academic Cohort</th>
                {heatmap.skills.slice(0, 8).map((s) => (
                  <th key={s.canonical_skill_id} className="p-3 text-center">
                    <div className="font-semibold text-white">{s.skill_name}</div>
                    <div className="text-caption text-slate-400 font-mono">{s.category}</div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {heatmap.matrix.map((row) => (
                <tr key={row.cohort_id} className="hover:bg-slate-800/30">
                  <td className="p-3 font-semibold text-slate-200">{row.cohort_name}</td>
                  {row.skills.slice(0, 8).map((c) => (
                    <td key={c.canonical_skill_id} className="p-3 text-center">
                      {c.is_suppressed ? (
                        <span className="px-2 py-0.5 rounded text-[10px] bg-slate-800/80 text-slate-400 font-mono">
                          &lt; 5 (Suppressed)
                        </span>
                      ) : (
                        <div className="inline-flex flex-col items-center">
                          <span className="font-bold text-indigo-300 font-mono">{c.coverage_pct}%</span>
                          <span className="text-[10px] text-slate-500 font-mono">({c.student_count} stu)</span>
                        </div>
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>

          <div className="mt-6 p-3 rounded-lg bg-blue-950/20 border border-blue-500/20 text-[11px] text-blue-300">
            {heatmap.privacy_disclaimer}
          </div>
        </GlassEffect>
      )}
    </div>
  );
}

// ============================================================================
// TAB 6: CAREER ADVISOR WORKSPACE (TASK H)
// ============================================================================
function AdvisorTab({ org }: { org: Organization }) {
  const [students, setStudents] = useState<ConsentedStudentListItem[]>([]);
  const [selectedStudentId, setSelectedStudentId] = useState<string>("");
  const [profile, setProfile] = useState<AdvisorStudentProfile | null>(null);
  const [notes, setNotes] = useState<AdvisorNote[]>([]);
  const [newNote, setNewNote] = useState("");
  const [isSharedWithStudent, setIsSharedWithStudent] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    InstitutionalApi.listConsentedStudents(org.id)
      .then((res) => {
        setStudents(res);
        if (res.length > 0) setSelectedStudentId(String(res[0]?.student_id ?? ""));
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [org.id]);

  const loadProfileAndNotes = useCallback(async () => {
    if (!selectedStudentId) return;
    try {
      const [prof, nList] = await Promise.all([
        InstitutionalApi.getStudentScopedProfile(org.id, selectedStudentId),
        InstitutionalApi.listAdvisorNotes(org.id, selectedStudentId),
      ]);
      setProfile(prof);
      setNotes(nList);
    } catch (err: unknown) {
      alert(getErrorMessage(err, "Failed to load candidate profile"));
    }
  }, [org.id, selectedStudentId]);

  useEffect(() => {
    loadProfileAndNotes();
  }, [loadProfileAndNotes]);

  const handleCreateNote = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedStudentId || !newNote.trim()) return;
    try {
      await InstitutionalApi.createAdvisorNote(org.id, selectedStudentId, {
        note_text: newNote,
        is_shared_with_student: isSharedWithStudent,
      });
      setNewNote("");
      await loadProfileAndNotes();
    } catch (err: unknown) {
      alert(getErrorMessage(err, "Failed to record note"));
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60">
        <div className="flex items-center gap-2 mb-1">
          <ShieldCheck className="w-5 h-5 text-indigo-400" />
          <h3 className="text-base font-semibold text-white">Career Advisor Workspace</h3>
        </div>
        <p className="text-xs text-slate-400">
          Provides authorized advisors with scoped student profiles backed by explicit candidate consent. All advisor
          guidance notes are securely encrypted in PostgreSQL storage using <strong>AES-256 (PgpEncryptedText)</strong>.
        </p>
      </GlassEffect>

      {loading ? (
        <GlassEffect className="p-10 text-center rounded-2xl border border-slate-800 bg-slate-900/60 text-slate-400 text-xs">
          Loading consented candidates...
        </GlassEffect>
      ) : students.length === 0 ? (
        <GlassEffect className="p-10 text-center rounded-2xl border border-slate-800 bg-slate-900/60 text-slate-400 text-xs">
          No candidates have granted active data shares to this institution yet.
        </GlassEffect>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Candidate Selector */}
          <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60">
            <h4 className="text-xs font-semibold text-slate-300 uppercase tracking-wider mb-3">
              Consented Candidates ({students.length})
            </h4>
            <div className="flex flex-col gap-2">
              {students.map((s) => {
                const isSelected = s.student_id === selectedStudentId;
                return (
                  <button
                    key={s.student_id}
                    onClick={() => setSelectedStudentId(s.student_id)}
                    className={`p-3 rounded-xl text-left border transition ${
                      isSelected
                        ? "bg-indigo-950/60 border-indigo-500/60 text-white"
                        : "bg-slate-800/40 border-slate-800 text-slate-300 hover:bg-slate-800"
                    }`}
                  >
                    <div className="font-semibold text-xs text-white">{s.student_name || "Candidate"}</div>
                    <div className="text-[11px] text-slate-400">{s.student_email}</div>
                    <div className="mt-2 flex flex-wrap gap-1">
                      {s.consented_scopes?.map((sc: string) => (
                        <span key={sc} className="px-1.5 py-0.5 rounded text-caption bg-slate-800 text-indigo-300 font-mono">
                          {sc}
                        </span>
                      ))}
                    </div>
                  </button>
                );
              })}
            </div>
          </GlassEffect>

          {/* Profile & Notes (2 Cols) */}
          <div className="lg:col-span-2 flex flex-col gap-6">
            {profile ? (
              <>
                {/* Profile Snapshot */}
                <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60">
                  <div className="flex items-center justify-between mb-4">
                    <div>
                      <h3 className="text-base font-bold text-white">{profile.student_name}</h3>
                      <p className="text-xs text-slate-400">{profile.student_email} • Target: {profile.target_role || "Not specified"}</p>
                    </div>
                    <span className="px-2.5 py-1 rounded text-xs font-medium bg-emerald-950/60 text-emerald-400 border border-emerald-500/30">
                      Consented Scopes: {profile.consented_scopes.join(", ")}
                    </span>
                  </div>

                  {profile.verified_skills && (
                    <div className="mt-4">
                      <h5 className="text-xs font-semibold text-slate-300 mb-2">Verified Skills ({profile.verified_skills.length})</h5>
                      <div className="flex flex-wrap gap-1.5">
                        {profile.verified_skills.map((sk) => (
                          <span key={sk.id} className="px-2 py-1 rounded bg-slate-800 border border-slate-700 text-slate-200 text-xs">
                            {sk.skill_name} <span className="text-indigo-400 font-mono">({Math.round(sk.self_proficiency)}%)</span>
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </GlassEffect>

                {/* AES-256 Encrypted Notes */}
                <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60">
                  <div className="flex items-center justify-between mb-4">
                    <div className="flex items-center gap-2">
                      <Lock className="w-4 h-4 text-emerald-400" />
                      <h4 className="text-sm font-semibold text-white">Confidential Advisor Notes (AES-256 Encrypted)</h4>
                    </div>
                    <span className="text-[11px] text-slate-400">Stored as encrypted ciphertext</span>
                  </div>

                  <form onSubmit={handleCreateNote} className="mb-6 flex flex-col gap-2.5">
                    <textarea
                      rows={3}
                      value={newNote}
                      onChange={(e) => setNewNote(e.target.value)}
                      placeholder="Add confidential advisor observation, academic guidance or placement recommendation..."
                      className="w-full bg-slate-800/80 border border-slate-700 rounded-lg p-2.5 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-indigo-500"
                    />
                    <div className="flex items-center justify-between">
                      <label className="flex items-center gap-2 text-xs text-slate-400">
                        <input
                          type="checkbox"
                          checked={isSharedWithStudent}
                          onChange={(e) => setIsSharedWithStudent(e.target.checked)}
                          className="rounded bg-slate-800 border-slate-700 text-indigo-600 focus:ring-0"
                        />
                        <span>Visible to candidate in their portal</span>
                      </label>
                      <button
                        type="submit"
                        className="px-4 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium shadow"
                      >
                        Save Encrypted Note
                      </button>
                    </div>
                  </form>

                  <div className="divide-y divide-slate-800">
                    {notes.map((n) => (
                      <div key={n.id} className="py-3 text-xs">
                        <div className="flex items-center justify-between text-slate-400 text-[10px] mb-1">
                          <span>{new Date(n.created_at).toLocaleString()}</span>
                          <span className={n.is_shared_with_student ? "text-indigo-400" : "text-amber-400"}>
                            {n.is_shared_with_student ? "Shared with Student" : "Private Advisor Only"}
                          </span>
                        </div>
                        <p className="text-slate-200">{n.note_text}</p>
                      </div>
                    ))}
                  </div>
                </GlassEffect>
              </>
            ) : (
              <GlassEffect className="p-12 text-center rounded-2xl border border-slate-800 bg-slate-900/60 text-slate-400 text-xs">
                Select a candidate on the left to review their profile and guidance notes.
              </GlassEffect>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

// ============================================================================
// TAB 7: INSTITUTIONAL ROADMAP TEMPLATES (TASK I)
// ============================================================================
function TemplatesTab({ org }: { org: Organization }) {
  const [templates, setTemplates] = useState<RoadmapTemplate[]>([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [title, setTitle] = useState("");
  const [role, setRole] = useState("Site Reliability Engineer");
  const [skillsStr, setSkillsStr] = useState("python, kubernetes, terraform, prometheus");

  const loadTemplates = useCallback(async () => {
    setLoading(true);
    try {
      const res = await InstitutionalApi.listRoadmapTemplates(org.id);
      setTemplates(res);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  }, [org.id]);

  useEffect(() => {
    loadTemplates();
  }, [loadTemplates]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const clusters = skillsStr.split(",").map((s) => s.trim().toLowerCase()).filter(Boolean);
      await InstitutionalApi.createRoadmapTemplate(org.id, {
        title,
        target_role: role,
        target_skill_clusters: clusters,
      });
      setShowModal(false);
      setTitle("");
      await loadTemplates();
    } catch (err: unknown) {
      alert(getErrorMessage(err, "Failed to create roadmap template"));
    }
  };

  const handleAdopt = async (templateId: string) => {
    try {
      const res = await InstitutionalApi.adoptRoadmapTemplate(org.id, templateId);
      alert(
        `Template "${res.template_title}" adopted!\nCreated ${res.personalized_new_items_count} personalized roadmap items for your profile gaps.`
      );
    } catch (err: unknown) {
      alert(getErrorMessage(err, "Failed to adopt roadmap template"));
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-indigo-400" />
            <h3 className="text-base font-semibold text-white">Departmental Roadmap Templates</h3>
          </div>
          <p className="text-xs text-slate-400 mt-0.5">
            Structured skill acquisition paths designed by faculty and advisors. Students personalize and adopt templates
            directly into their individual learning roadmaps without overwriting existing progress.
          </p>
        </div>

        <button
          onClick={() => setShowModal(true)}
          className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold flex items-center gap-1.5 shadow"
        >
          <Plus className="w-4 h-4" />
          <span>New Roadmap Template</span>
        </button>
      </GlassEffect>

      {loading ? (
        <div className="p-10 text-center text-slate-400 text-xs">Loading templates...</div>
      ) : templates.length === 0 ? (
        <GlassEffect className="p-10 text-center rounded-2xl border border-slate-800 bg-slate-900/60 text-slate-400 text-xs">
          No templates established. Create institutional learning paths for roles like Cloud SRE, Data Engineer, or Full-Stack.
        </GlassEffect>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {templates.map((tpl) => (
            <GlassEffect key={tpl.id} className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60 flex flex-col justify-between">
              <div>
                <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-indigo-950/60 text-indigo-300 border border-indigo-500/30">
                  {tpl.target_role}
                </span>
                <h4 className="text-base font-bold text-white mt-2 mb-1">{tpl.title}</h4>
                <p className="text-xs text-slate-400 mb-4">{tpl.skill_clusters?.length || 0} Target Skill Competencies</p>

                <div className="flex flex-wrap gap-1.5 mb-6">
                  {tpl.skill_clusters?.map((sk) => (
                    <span key={sk} className="px-2 py-1 rounded bg-slate-800 text-slate-300 text-[11px] font-mono">
                      {sk}
                    </span>
                  ))}
                </div>
              </div>

              <button
                onClick={() => handleAdopt(tpl.id)}
                className="w-full py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold flex items-center justify-center gap-2 transition"
              >
                <span>Adopt for My Profile</span>
                <ArrowRight className="w-3.5 h-3.5 text-indigo-400" />
              </button>
            </GlassEffect>
          ))}
        </div>
      )}

      {/* New Template Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4">
          <GlassEffect className="w-full max-w-md p-6 rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
            <h3 className="text-base font-bold text-white mb-4">Create Roadmap Template</h3>
            <form onSubmit={handleCreate} className="flex flex-col gap-3 text-xs">
              <div>
                <label className="block text-slate-300 mb-1">Template Title</label>
                <input
                  type="text"
                  required
                  placeholder="Cloud SRE Mastery Template"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded px-3 py-2 text-slate-200"
                />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Target Market Role</label>
                <input
                  type="text"
                  required
                  placeholder="Site Reliability Engineer"
                  value={role}
                  onChange={(e) => setRole(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded px-3 py-2 text-slate-200"
                />
              </div>
              <div>
                <label className="block text-slate-300 mb-1">Skill Clusters (Comma-separated)</label>
                <input
                  type="text"
                  required
                  value={skillsStr}
                  onChange={(e) => setSkillsStr(e.target.value)}
                  className="w-full bg-slate-800 border border-slate-700 rounded px-3 py-2 text-slate-200 font-mono"
                />
              </div>
              <div className="flex justify-end gap-2 mt-3">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="px-3 py-1.5 bg-slate-800 rounded text-slate-300"
                >
                  Cancel
                </button>
                <button type="submit" className="px-3 py-1.5 bg-indigo-600 rounded text-white font-medium">
                  Publish Template
                </button>
              </div>
            </form>
          </GlassEffect>
        </div>
      )}
    </div>
  );
}

// ============================================================================
// TAB 8: PLACEMENT & OUTCOME INTELLIGENCE (TASK J - n >= 30)
// ============================================================================
function OutcomesTab({ org }: { org: Organization }) {
  const [analytics, setAnalytics] = useState<PlacementAnalytics | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    InstitutionalApi.getPlacementAnalytics(org.id)
      .then(setAnalytics)
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [org.id]);

  return (
    <div className="flex flex-col gap-6">
      <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60">
        <div className="flex items-center gap-2 mb-2">
          <Briefcase className="w-5 h-5 text-indigo-400" />
          <h3 className="text-base font-semibold text-white">Consented Placement & Outcome Intelligence</h3>
        </div>
        <p className="text-xs text-slate-400 max-w-3xl">
          Aggregates self-reported application milestones (interviews, offers, acceptances) for students who have explicitly
          opted in to research sharing. To protect individual student privacy, strict <strong>Cohort Protection (n &ge; 30)</strong> is enforced.
        </p>
      </GlassEffect>

      {loading ? (
        <div className="p-10 text-center text-slate-400 text-xs">Loading placement metrics...</div>
      ) : analytics?.privacy_suppression ? (
        <GlassEffect className="p-10 rounded-2xl border border-amber-500/30 bg-amber-950/20 text-center">
          <AlertTriangle className="w-10 h-10 text-amber-400 mx-auto mb-3" />
          <h4 className="text-base font-bold text-amber-200 mb-2">Privacy Suppression Active</h4>
          <p className="text-xs text-amber-300/80 max-w-md mx-auto mb-4">
            {analytics.message ||
              `Cohort size (n < ${analytics.minimum_required_cohort_size || 30}) requires suppression to prevent statistical re-identification.`}
          </p>
          <span className="px-3 py-1 rounded-full text-[11px] font-mono bg-amber-900/40 border border-amber-500/40 text-amber-200">
            Current Enrolled Consented Candidates: {analytics.consented_candidates_count ?? 0} / 30 Required
          </span>
        </GlassEffect>
      ) : analytics ? (
        <div className="flex flex-col gap-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <Metric
              label="CONSENTED COHORT SIZE"
              value={analytics.consented_candidate_cohort_size ?? 0}
              detail="Eligible distinct candidates"
            />
            <Metric
              label="TOTAL REPORTED APPS"
              value={analytics.total_reported_applications ?? 0}
              detail="Self-reported job submissions"
            />
            <Metric
              label="DESCRIPTIVE INTERVIEW RATE"
              value={`${analytics.descriptive_interview_rate_pct ?? 0}%`}
              detail="Applications progressing to interview"
            />
            <Metric
              label="DESCRIPTIVE OFFER RATE"
              value={`${analytics.descriptive_offer_rate_pct ?? 0}%`}
              detail="Applications receiving offers"
            />
          </div>

          <div className="p-4 rounded-xl bg-slate-800/40 border border-slate-700/60 text-xs text-slate-400 italic">
            {analytics.disclaimer}
          </div>
        </div>
      ) : null}
    </div>
  );
}

// ============================================================================
// TAB 9: REPORTS & RFC-4180 CSV EXPORTS (TASK K)
// ============================================================================
function ReportsTab({ org }: { org: Organization }) {
  const [programs, setPrograms] = useState<AcademicProgram[]>([]);
  const [selectedProgId, setSelectedProgId] = useState<string>("");
  const [previewJson, setPreviewJson] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    InstitutionalApi.listPrograms(org.id).then((p) => {
      setPrograms(p);
      if (p.length > 0) setSelectedProgId(p[0]?.id ?? "");
    });
  }, [org.id]);

  const loadPreview = async (type: string) => {
    if (!selectedProgId) return;
    setLoading(true);
    try {
      const res = await InstitutionalApi.getReportJson(org.id, type, { program_id: selectedProgId });
      setPreviewJson(res);
    } catch (err: unknown) {
      alert(getErrorMessage(err, "Failed to load report"));
    } finally {
      setLoading(false);
    }
  };

  const getCsvUrl = (type: string) => {
    return InstitutionalApi.getReportCsvUrl(org.id, type, { program_id: selectedProgId });
  };

  return (
    <div className="flex flex-col gap-6">
      <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60">
        <h3 className="text-base font-semibold text-white mb-2">Institutional Report Bundles & RFC-4180 CSV Exports</h3>
        <p className="text-xs text-slate-400 mb-4">
          Export verified curriculum gap benchmarks, cohort heatmap matrices, and program coverage statistics
          for institutional governance and accreditation reviews.
        </p>

        <div className="flex items-center gap-3">
          <label className="text-xs font-semibold text-slate-300">Target Program:</label>
          <select
            value={selectedProgId}
            onChange={(e) => setSelectedProgId(e.target.value)}
            className="bg-slate-800 border border-slate-700 text-slate-200 text-xs rounded-lg px-3 py-1.5"
          >
            {programs.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.code})
              </option>
            ))}
          </select>
        </div>
      </GlassEffect>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {[
          {
            type: "curriculum_gap",
            title: "Curriculum Gap Report",
            desc: "Critical & important gaps benchmarked against active market job postings.",
          },
          {
            type: "skill_coverage",
            title: "Taxonomy Coverage Report",
            desc: "Category-by-category program taxonomy coverage and approved course counts.",
          },
          {
            type: "cohort_analysis",
            title: "Cohort Analysis Report",
            desc: "Aggregated skill matrices with small-cell privacy suppression.",
          },
        ].map((r) => (
          <GlassEffect key={r.type} className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60 flex flex-col justify-between">
            <div>
              <h4 className="text-sm font-bold text-white mb-1">{r.title}</h4>
              <p className="text-xs text-slate-400 mb-4">{r.desc}</p>
            </div>

            <div className="flex items-center gap-2 pt-4 border-t border-slate-800">
              <button
                onClick={() => loadPreview(r.type)}
                disabled={loading}
                className="flex-1 py-1.5 rounded bg-slate-800 hover:bg-slate-700 disabled:opacity-50 text-slate-300 text-xs font-medium flex items-center justify-center gap-1"
              >
                {loading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Eye className="w-3.5 h-3.5" />}
                <span>Preview JSON</span>
              </button>
              <a
                href={getCsvUrl(r.type)}
                download
                className="flex-1 py-1.5 rounded bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium flex items-center justify-center gap-1"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Export CSV</span>
              </a>
            </div>
          </GlassEffect>
        ))}
      </div>

      {previewJson && (
        <GlassEffect className="p-6 rounded-2xl border border-slate-800 bg-slate-900/60">
          <div className="flex items-center justify-between mb-2">
            <h4 className="text-xs font-semibold text-slate-300">Report JSON Preview</h4>
            <button onClick={() => setPreviewJson(null)} className="text-xs text-slate-400 hover:text-white">
              Close Preview
            </button>
          </div>
          <pre className="p-4 rounded-xl bg-slate-950 text-indigo-300 font-mono text-[11px] overflow-auto max-h-96">
            {JSON.stringify(previewJson, null, 2)}
          </pre>
        </GlassEffect>
      )}
    </div>
  );
}
