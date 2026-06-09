/**
 * DetailModal — full view of a knowledge unit.
 * Opens when the user clicks a DraftCard.
 *
 * Shows: full body (not truncated), author, type, confidence,
 * source link, entities, department, and approve/reject actions.
 */

import { useEffect } from "react";
import { KnowledgeUnit } from "../api/knowledge";

interface Props {
  unit: KnowledgeUnit;
  onClose: () => void;
  onApprove: (id: string) => void;
  onReject: (id: string) => void;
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

export default function DetailModal({ unit, onClose, onApprove, onReject, isLoading }: Props) {
  // Close on Escape key
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [onClose]);

  return (
    // Backdrop — click outside to close
    <div
      className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4"
      onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
    >
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-2xl max-h-[90vh] flex flex-col">

        {/* Header */}
        <div className="flex items-start justify-between p-6 border-b border-gray-100">
          <div className="flex items-center gap-3 flex-wrap">
            <span className={`text-xs font-semibold px-2.5 py-1 rounded-full uppercase tracking-wide ${TYPE_STYLES[unit.type] ?? "bg-gray-100 text-gray-600"}`}>
              {unit.type}
            </span>
            <span className={`text-sm font-semibold ${confidenceColor(unit.confidence)}`}>
              {Math.round(unit.confidence * 100)}% confidence
            </span>
            <span className="text-xs bg-gray-100 text-gray-500 px-2.5 py-1 rounded-full">
              {unit.department}
            </span>
          </div>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-gray-600 text-xl font-light ml-4 shrink-0"
          >
            ✕
          </button>
        </div>

        {/* Scrollable body */}
        <div className="overflow-y-auto flex-1 p-6 flex flex-col gap-5">

          {/* Title */}
          <h2 className="text-xl font-bold text-gray-900 leading-snug">
            {unit.title}
          </h2>

          {/* Author + source */}
          <div className="flex flex-col gap-1.5">
            <div className="flex items-center gap-2 text-sm text-gray-600">
              <span className="text-gray-400">Author:</span>
              <a
                href={`https://github.com/${unit.author}`}
                target="_blank"
                rel="noopener noreferrer"
                className="font-medium text-gray-800 hover:text-blue-600 hover:underline"
              >
                @{unit.author}
              </a>
              <span className="text-gray-300">·</span>
              <span className="text-gray-400 text-xs">
                {new Date(unit.created_at).toLocaleDateString()}
              </span>
            </div>
            <div className="flex items-center gap-2 text-sm">
              <span className="text-gray-400">Source:</span>
              <a
                href={unit.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="text-blue-500 hover:underline text-xs truncate"
              >
                {unit.source_url}
              </a>
            </div>
          </div>

          {/* Full body — this is what was truncated on the card */}
          <div className="bg-gray-50 rounded-xl p-4 text-sm text-gray-700 leading-relaxed whitespace-pre-wrap">
            {unit.body}
          </div>

          {/* Tags */}
          {unit.entities.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {unit.entities.map((tag) => (
                <span key={tag} className="text-xs bg-gray-100 text-gray-500 px-2.5 py-1 rounded-full">
                  {tag}
                </span>
              ))}
            </div>
          )}
        </div>

        {/* Footer — action buttons */}
        {unit.status === "DRAFT" && (
          <div className="flex gap-3 p-6 border-t border-gray-100">
            <button
              onClick={() => { onApprove(unit.id); onClose(); }}
              disabled={isLoading}
              className="flex-1 bg-green-600 hover:bg-green-700 disabled:opacity-50 text-white font-medium py-2.5 px-4 rounded-xl transition-colors"
            >
              ✓ Approve & Publish
            </button>
            <button
              onClick={() => { onReject(unit.id); onClose(); }}
              disabled={isLoading}
              className="flex-1 bg-white hover:bg-red-50 disabled:opacity-50 text-red-600 border border-red-200 font-medium py-2.5 px-4 rounded-xl transition-colors"
            >
              ✕ Reject
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
