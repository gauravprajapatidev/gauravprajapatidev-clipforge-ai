import { Activity, Clapperboard, FolderOpen, Gauge, Plus, Settings2, Video } from "lucide-react";

const cards = [
  { label: "Projects", value: "0", icon: FolderOpen },
  { label: "Clips generated", value: "0", icon: Clapperboard },
  { label: "Active jobs", value: "0", icon: Activity },
  { label: "Processing mode", value: "Local", icon: Gauge }
];

export default function Home() {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-7xl flex-col gap-8 px-6 py-8 lg:px-10">
      <header className="flex items-center justify-between border-b border-white/10 pb-6">
        <div className="flex items-center gap-3">
          <div className="rounded-xl bg-indigo-400/15 p-2 text-indigo-200"><Video size={24} /></div>
          <div>
            <p className="text-lg font-semibold tracking-tight">ClipForge AI</p>
            <p className="text-xs text-slate-400">Local video clipping studio</p>
          </div>
        </div>
        <button className="rounded-lg border border-white/10 p-2 text-slate-300 hover:bg-white/5" aria-label="Settings">
          <Settings2 size={19} />
        </button>
      </header>

      <section className="flex flex-col justify-between gap-5 sm:flex-row sm:items-end">
        <div>
          <p className="mb-2 text-sm font-medium text-indigo-300">WORKSPACE OVERVIEW</p>
          <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Create clips automatically.</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-400">
            Turn long-form videos into vertical short-form content using local AI processing.
          </p>
        </div>
        <button className="inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-400 px-4 py-3 text-sm font-semibold text-slate-950 hover:bg-indigo-300">
          <Plus size={17} /> New project
        </button>
      </section>

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map(({ label, value, icon: Icon }) => (
          <div key={label} className="rounded-2xl border border-white/10 bg-slate-900/70 p-5">
            <div className="flex items-center justify-between text-slate-400">
              <span className="text-sm">{label}</span><Icon size={18} />
            </div>
            <p className="mt-5 text-3xl font-semibold">{value}</p>
          </div>
        ))}
      </section>

      <section className="rounded-2xl border border-dashed border-indigo-300/30 bg-indigo-300/[0.04] p-8 sm:p-12">
        <div className="mx-auto flex max-w-xl flex-col items-center text-center">
          <div className="rounded-2xl bg-indigo-300/10 p-4 text-indigo-200"><Video size={30} /></div>
          <h2 className="mt-5 text-xl font-semibold">Your workspace is ready</h2>
          <p className="mt-2 text-sm leading-6 text-slate-400">
            Create a project to start building your local clipping workflow. Video ingestion and AI processing adapters are the next implementation milestones.
          </p>
          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <span className="rounded-full border border-white/10 px-3 py-1 text-xs text-slate-300">9:16 output</span>
            <span className="rounded-full border border-white/10 px-3 py-1 text-xs text-slate-300">Local-first</span>
            <span className="rounded-full border border-white/10 px-3 py-1 text-xs text-slate-300">Automatic workflow</span>
          </div>
        </div>
      </section>

      <footer className="mt-auto border-t border-white/10 pt-5 text-xs text-slate-500">
        ClipForge AI · Base scaffold · Processing engine not yet integrated
      </footer>
    </main>
  );
}
