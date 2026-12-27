import Link from "next/link";
import { Hero } from "@/components/Hero";
import { Wordmark } from "@/components/Logo";
import { Refill } from "@/components/Refill";
import { Showcase } from "@/components/Showcase";

const SCREENS = [
  ["/sandbox", "Sandbox"],
  ["/console", "Owner’s console"],
  ["/enquiries", "Enquiries"],
];

export default function Landing() {
  return (
    <div className="bg-page">
      <header className="sticky top-0 z-10 border-b border-border bg-page">
        <div className="mx-auto flex h-14 max-w-landing items-center justify-between px-4 sm:px-6 lg:px-8">
          <Link href="/" className="flex h-11 items-center rounded-control">
            <Wordmark />
          </Link>
          <nav aria-label="Pages" className="flex text-sm text-muted">
            <a href="#how" className="hidden h-11 items-center px-4 hover:text-foreground sm:flex">
              How it works
            </a>
            {SCREENS.map(([to, name], index) => (
              <Link key={to} href={to} className={`${index ? "hidden sm:flex" : "flex"} h-11 items-center px-4 last:pr-0 hover:text-foreground`}>
                {name}
              </Link>
            ))}
          </nav>
        </div>
      </header>

      <main>
        <div className="mx-auto max-w-landing px-4 pb-16 sm:px-6 lg:px-8 lg:pb-24">
          <Hero />
        </div>
        <Refill />
        <Showcase />
      </main>

      <footer className="mx-auto max-w-landing px-4 py-8 text-sm text-muted sm:px-6 lg:px-8">
        Everyone here is invented, and so are the prices.
      </footer>
    </div>
  );
}
