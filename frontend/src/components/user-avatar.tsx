import { Avatar, AvatarImage, AvatarFallback } from "@/components/ui/avatar";
import { cn } from "@/lib/utils";
// Photos already shown on this page appear instantly when a card remounts.
const shown = new Set<string>();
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
      {pictureId && (
        <AvatarImage
          src={`/api/pictures/${pictureId}`}
          alt=""
          className={shown.has(pictureId) ? undefined : "avatar-fade"}
          onLoadingStatusChange={(status) => {
            if (status === "loaded") shown.add(pictureId);
          }}
        />
      )}
      <AvatarFallback>
        {name.replace(/^@/, "").slice(0, 1).toUpperCase()}
      </AvatarFallback>
    </Avatar>
  );
}
