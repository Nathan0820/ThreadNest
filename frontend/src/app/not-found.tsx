import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { NestMark } from "@/components/brand";
import { Button } from "@/components/ui/button";
export default function NotFound() {
  return (
    <div className="empty-state">
      <span className="empty-icon">
        <NestMark />
      </span>
      <h1>A little off the beaten path.</h1>
      <p>We couldn’t find this page. There’s more to explore back home.</p>
      <Button asChild variant="outline">
        <Link href="/">
          <ArrowLeft size={15} />
          Back to home
        </Link>
      </Button>
    </div>
  );
}
