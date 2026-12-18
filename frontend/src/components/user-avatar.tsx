import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { cn } from "@/lib/utils";
export function UserAvatar({
  name,
  className,
}: {
  name: string;
  className?: string;
}) {
  return (
    <Avatar className={cn("user-avatar", className)} aria-hidden="true">
      <AvatarFallback>
        {name.replace(/^@/, "").slice(0, 1).toUpperCase()}
      </AvatarFallback>
    </Avatar>
  );
}
