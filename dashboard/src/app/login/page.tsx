import { LoginForm } from "./LoginForm";

export const metadata = { title: "Sign in — SIMON Vision" };

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string }>;
}) {
  const next = (await searchParams).next ?? "/";
  return (
    <div className="max-w-sm mx-auto mt-16 card p-6 flex flex-col gap-4">
      <div>
        <h1 className="text-lg font-semibold text-ink-1">Sign in</h1>
        <p className="text-sm text-ink-2">SIMON Vision dashboard</p>
      </div>
      <LoginForm next={next} />
    </div>
  );
}
