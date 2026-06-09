/**
 * DepartmentSelector — dropdown to filter the dashboard by team/department.
 * Each department maps to a different knowledge source in the future:
 *   IT/Tech   → GitHub PRs, code repos
 *   HR        → Notion HR pages, Slack #hr channel
 *   Operations → Notion wiki, Slack #ops channel
 *   Sales     → Notion playbooks, Slack #sales channel
 *   General   → Company-wide knowledge
 */

interface Props {
  value: string;
  onChange: (dept: string) => void;
  counts: Record<string, number>; // draft count per department
}

const DEPARTMENTS = ["All", "IT/Tech", "HR", "Operations", "Sales", "General"];

// Color dot for each department
const DEPT_COLORS: Record<string, string> = {
  "IT/Tech":    "bg-blue-500",
  "HR":         "bg-pink-500",
  "Operations": "bg-orange-500",
  "Sales":      "bg-green-500",
  "General":    "bg-purple-500",
  "All":        "bg-gray-400",
};

export default function DepartmentSelector({ value, onChange, counts }: Props) {
  return (
    <div className="flex gap-2 flex-wrap">
      {DEPARTMENTS.map((dept) => {
        const isActive = value === dept;
        const count = dept === "All"
          ? Object.values(counts).reduce((a, b) => a + b, 0)
          : (counts[dept] ?? 0);

        return (
          <button
            key={dept}
            onClick={() => onChange(dept)}
            className={`
              flex items-center gap-2 px-4 py-2 rounded-full text-sm font-medium transition-all
              ${isActive
                ? "bg-gray-900 text-white shadow-md"
                : "bg-white text-gray-600 border border-gray-200 hover:border-gray-400"
              }
            `}
          >
            {/* Colored dot */}
            <span className={`w-2 h-2 rounded-full ${DEPT_COLORS[dept]}`} />
            {dept}
            {/* Draft count badge */}
            {count > 0 && (
              <span className={`
                text-xs px-1.5 py-0.5 rounded-full font-bold
                ${isActive ? "bg-white text-gray-900" : "bg-gray-100 text-gray-600"}
              `}>
                {count}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
