import { Avatar, AvatarImage, AvatarFallback } from "@/components/ui/avatar";
import { cn } from "@/lib/utils";
export function UserAvatar({
  name,
  pictureId,
  className,
}: {
  name: string;
  pictureId?: string | null;
  className?: string;
}) {
  return (
    <Avatar className={cn("user-avatar", className)} aria-hidden="true">
      {pictureId && <AvatarImage src={`/api/pictures/${pictureId}`} alt="" />}
      <AvatarFallback>
        {name.replace(/^@/, "").slice(0, 1).toUpperCase()}
      </AvatarFallback>
    </Avatar>
  );
}
