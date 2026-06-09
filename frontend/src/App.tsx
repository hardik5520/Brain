/**
 * App — main dashboard for Company Brain.
 *
 * Layout:
 *   Header
 *   Department selector tabs (IT/Tech | HR | Operations | Sales | General)
 *   Stats bar (total drafts / approved / rejected for selected dept)
 *   Draft cards grid — approve or reject each one
 */

import { useEffect, useState, useCallback } from "react";
import {
  KnowledgeUnit,
  listUnits,
  approveUnit,
  rejectUnit,
} from "./api/knowledge";
import DepartmentSelector from "./components/DepartmentSelector";
import DraftCard from "./components/DraftCard";
import DetailModal from "./components/DetailModal";

const DEPARTMENTS = ["IT/Tech", "HR", "Operations", "Sales", "General"];

export default function App() {
  const [selectedDept, setSelectedDept] = useState("All");
  const [drafts, setDrafts] = useState<KnowledgeUnit[]>([]);
  const [approved, setApproved] = useState<KnowledgeUnit[]>([]);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState<string | null>(null);
  const [selectedUnit, setSelectedUnit] = useState<KnowledgeUnit | null>(null); // open in modal
  const [error, setError] = useState<string | null>(null);

  // Count how many drafts exist per department (for the badge on each tab)
  const [draftCounts, setDraftCounts] = useState<Record<string, number>>({});

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const dept = selectedDept === "All" ? undefined : selectedDept;

      // Fetch drafts and approved units for the selected department
      const [draftData, approvedData] = await Promise.all([
        listUnits("DRAFT", dept),
        listUnits("PUBLISHED", dept),
      ]);

      setDrafts(draftData);
      setApproved(approvedData);

      // Compute per-department draft counts (always fetch all for badge accuracy)
      const allDrafts = await listUnits("DRAFT");
      const counts: Record<string, number> = {};
      for (const d of DEPARTMENTS) {
        counts[d] = allDrafts.filter((u) => u.department === d).length;
      }
      setDraftCounts(counts);
    } catch (e) {
      setError("Could not connect to the backend. Is the API server running?");
    } finally {
      setLoading(false);
    }
  }, [selectedDept]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const handleApprove = async (id: string) => {
    setActionLoading(id);
    try {
      await approveUnit(id);
      // Remove from drafts, refresh approved list
      setDrafts((prev) => prev.filter((u) => u.id !== id));
      fetchData();
    } catch {
      alert("Failed to approve — check the API server logs.");
    } finally {
      setActionLoading(null);
    }
  };

  const handleReject = async (id: string) => {
    setActionLoading(id);
    try {
      await rejectUnit(id);
      setDrafts((prev) => prev.filter((u) => u.id !== id));
      // Update badge counts
      setDraftCounts((prev) => {
        const unit = drafts.find((u) => u.id === id);
        if (!unit) return prev;
        return { ...prev, [unit.department]: Math.max(0, (prev[unit.department] ?? 0) - 1) };
      });
    } catch {
      alert("Failed to reject — check the API server logs.");
    } finally {
      setActionLoading(null);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50">

      {/* Header */}
      <header className="bg-white border-b border-gray-200 sticky top-0 z-10">
        <div className="max-w-6xl mx-auto px-6 py-4 flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold text-gray-900">🧠 Company Brain</h1>
            <p className="text-xs text-gray-500">Knowledge extracted from your company's sources</p>
          </div>
          <button
            onClick={fetchData}
            className="text-sm text-gray-500 hover:text-gray-900 border border-gray-200 px-3 py-1.5 rounded-lg hover:bg-gray-50 transition-colors"
          >
            ↻ Refresh
          </button>
        </div>
      </header>

      <main className="max-w-6xl mx-auto px-6 py-8 flex flex-col gap-6">

        {/* Department tabs */}
        <section>
          <h2 className="text-sm font-medium text-gray-500 mb-3 uppercase tracking-wider">
            Department
          </h2>
          <DepartmentSelector
            value={selectedDept}
            onChange={setSelectedDept}
            counts={draftCounts}
          />
        </section>

        {/* Stats bar */}
        <div className="grid grid-cols-3 gap-4">
          {[
            { label: "Pending Review", value: drafts.length, color: "text-yellow-600" },
            { label: "Published", value: approved.length, color: "text-green-600" },
            { label: "Department", value: selectedDept, color: "text-blue-600" },
          ].map(({ label, value, color }) => (
            <div key={label} className="bg-white rounded-xl border border-gray-200 px-5 py-4">
              <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">{label}</p>
              <p className={`text-2xl font-bold ${color}`}>{value}</p>
            </div>
          ))}
        </div>

        {/* Error state */}
        {error && (
          <div className="bg-red-50 border border-red-200 text-red-700 rounded-xl px-5 py-4 text-sm">
            {error}
          </div>
        )}

        {/* Draft review section */}
        <section>
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-semibold text-gray-900">
              Pending Review
              {drafts.length > 0 && (
                <span className="ml-2 text-sm font-normal text-gray-400">
                  ({drafts.length} units need your approval before agents can use them)
                </span>
              )}
            </h2>
          </div>

          {loading ? (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {[1, 2, 3].map((i) => (
                <div key={i} className="bg-white rounded-xl border border-gray-200 h-64 animate-pulse" />
              ))}
            </div>
          ) : drafts.length === 0 ? (
            <div className="bg-white rounded-xl border border-dashed border-gray-300 py-16 text-center">
              <p className="text-gray-400 text-sm">
                No drafts pending review for{" "}
                <span className="font-medium">{selectedDept}</span>.
              </p>
              <p className="text-gray-400 text-xs mt-1">
                Run an ingestion to extract new knowledge units.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {drafts.map((unit) => (
                <DraftCard
                  key={unit.id}
                  unit={unit}
                  onApprove={handleApprove}
                  onReject={handleReject}
                  onClick={setSelectedUnit}
                  isLoading={actionLoading === unit.id}
                />
              ))}
            </div>
          )}
        </section>

        {/* Published section — collapsed summary */}
        {approved.length > 0 && (
          <section>
            <h2 className="font-semibold text-gray-900 mb-4">
              Published Knowledge
              <span className="ml-2 text-sm font-normal text-gray-400">
                (visible to AI agents)
              </span>
            </h2>
            <div className="bg-white rounded-xl border border-gray-200 divide-y divide-gray-100">
              {approved.map((unit) => (
                <div key={unit.id} className="px-5 py-3 flex items-center justify-between gap-4">
                  <div className="flex items-center gap-3 min-w-0">
                    <span className={`text-xs font-semibold px-2 py-0.5 rounded-full shrink-0 ${
                      unit.type === "CONVENTION" ? "bg-blue-100 text-blue-700" :
                      unit.type === "DECISION"   ? "bg-purple-100 text-purple-700" :
                      unit.type === "PROCESS"    ? "bg-green-100 text-green-700" :
                                                   "bg-orange-100 text-orange-700"
                    }`}>
                      {unit.type}
                    </span>
                    <span className="text-sm text-gray-800 truncate">{unit.title}</span>
                  </div>
                  <a
                    href={unit.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-xs text-blue-400 hover:underline shrink-0"
                  >
                    Source ↗
                  </a>
                </div>
              ))}
            </div>
          </section>
        )}

      </main>

      {/* Detail modal — renders on top of everything when a card is clicked */}
      {selectedUnit && (
        <DetailModal
          unit={selectedUnit}
          onClose={() => setSelectedUnit(null)}
          onApprove={handleApprove}
          onReject={handleReject}
          isLoading={actionLoading === selectedUnit.id}
        />
      )}
    </div>
  );
}
