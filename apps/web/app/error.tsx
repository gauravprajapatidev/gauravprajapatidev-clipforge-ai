"use client";

export default function Error({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <main className="grid min-h-screen place-items-center px-6">
      <section className="max-w-md border border-white/10 bg-[#111614] p-6">
        <p className="section-kicker">WORKSPACE ERROR</p>
        <h1 className="mt-2 text-xl font-semibold">This view could not load.</h1>
        <p className="mt-2 text-sm leading-6 text-slate-400">Try loading the page again. Your local project data has not been changed.</p>
        <button className="primary-button mt-5" onClick={() => reset()}>Try again</button>
      </section>
    </main>
  );
}
