/**
 * DraftCard — compact card for one knowledge unit in the review grid.
 * Click anywhere on the card (except the buttons) to open the full DetailModal.
 */

import { KnowledgeUnit } from "../api/knowledge";

interface Props {
  unit: KnowledgeUnit;
  onApprove: (id: string) => void;
  onReject: (id: string) => void;
  onClick: (unit: KnowledgeUnit) => void;  // opens DetailModal
  isLoading?: boolean;
}

const TYPE_STYLES: Record<string, string> = {
  CONVENTION: "bg-blue-100 text-blue-800",
  DECISION:   "bg-purple-100 text-purple-800",
  PROCESS:    "bg-green-100 text-green-800",
  POLICY:     "bg-orange-100 text-orange-800",
};

function confidenceColor(score: number): string {
  if (score >= 0.8) return "text-green-600";
  if (score >= 0.6) return "text-yellow-600";
  return "text-red-500";
}

export default function DraftCard({ unit, onApprove, onReject, onClick, isLoading }: Props) {
  const bodyPreview = unit.body.length > 200
    ? unit.body.slice(0, 200) + "..."
    : unit.body;

  return (
    <div
      className="bg-white rounded-xl border border-gray-200 shadow-sm flex flex-col gap-3 hover:shadow-md hover:border-gray-300 transition-all cursor-pointer"
      onClick={() => onClick(unit)}
    >
      {/* Clickable content area */}
      <div className="p-5 flex flex-col gap-3">

        {/* Header: type + confidence */}
        <div className="flex items-center justify-between">
          <span className={`text-xs font-semibold px-2.5 py-1 rounded-full uppercase tracking-wide ${TYPE_STYLES[unit.type] ?? "bg-gray-100 text-gray-600"}`}>
            {unit.type}
          </span>
          <span className={`text-sm font-semibold ${confidenceColor(unit.confidence)}`}>
            {Math.round(unit.confidence * 100)}%
          </span>
        </div>

        {/* Title */}
        <h3 className="font-semibold text-gray-900 text-base leading-snug">
          {unit.title}
        </h3>

        {/* Author */}
        <p className="text-xs text-gray-400">
          by <span className="text-gray-600 font-medium">@{unit.author}</span>
        </p>

        {/* Body preview */}
        <p className="text-sm text-gray-600 leading-relaxed">
          {bodyPreview}
        </p>

        {/* "Read more" hint */}
        {unit.body.length > 200 && (
          <p className="text-xs text-blue-400 font-medium">Click to read full details →</p>
        )}

        {/* Tags */}
        {unit.entities.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {unit.entities.slice(0, 4).map((tag) => (
              <span key={tag} className="text-xs bg-gray-100 text-gray-500 px-2 py-0.5 rounded-full">
                {tag}
              </span>
            ))}
          </div>
        )}
      </div>

      {/* Action buttons — stop propagation so clicking them doesn't open modal */}
      <div
        className="flex gap-2 px-5 pb-5"
        onClick={(e) => e.stopPropagation()}
      >
        <button
          onClick={() => onApprove(unit.id)}
          disabled={isLoading}
          className="flex-1 bg-green-600 hover:bg-green-700 disabled:opacity-50 text-white text-sm font-medium py-2 px-4 rounded-lg transition-colors"
        >
          ✓ Approve
        </button>
        <button
          onClick={() => onReject(unit.id)}
          disabled={isLoading}
          className="flex-1 bg-white hover:bg-red-50 disabled:opacity-50 text-red-600 border border-red-200 text-sm font-medium py-2 px-4 rounded-lg transition-colors"
        >
          ✕ Reject
        </button>
      </div>
    </div>
  );
}
