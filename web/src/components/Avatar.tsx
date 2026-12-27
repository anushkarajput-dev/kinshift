import { initialsOf } from "@/lib/story";

const SIZE = { small: "size-8 text-xs", regular: "size-12 text-base", large: "size-16 text-2xl" };

/** A person's initials, the way a phone shows someone with no photo. Everyone
 *  here is invented, so nobody has one. The name is always beside it. */
export function Avatar({ name, size = "regular" }: { name: string; size?: keyof typeof SIZE }) {
  return (
    <span aria-hidden="true" className={`grid shrink-0 place-items-center rounded-pill bg-avatar font-semibold text-avatar-foreground ${SIZE[size]}`}>
      {initialsOf(name)}
    </span>
  );
}
