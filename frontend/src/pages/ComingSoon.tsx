import { Construction } from "lucide-react";

export function ComingSoon({ features }: { features: string }) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-2xl border border-line border-dashed px-6 py-20 text-center">
      <Construction aria-hidden className="size-7 text-accent-soft" />
      <h2 className="font-semibold">Not built yet</h2>
      <p className="max-w-md text-ink-2 text-sm">Planned for this page: {features}.</p>
    </div>
  );
}
