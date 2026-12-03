// Product photo with a local placeholder. Uses only locally stored images —
// no external service, so it renders identically offline.
import { UtensilsCrossed } from "lucide-react";
import { productImageUrl } from "../lib/api";

export function ProductPhoto({
  imagePath,
  name,
  className = "",
}: {
  imagePath: string | null;
  name: string;
  className?: string;
}) {
  const src = productImageUrl(imagePath);
  if (!src) {
    return (
      <div className={`photo-fallback ${className}`} role="img" aria-label={name}>
        <UtensilsCrossed size={30} strokeWidth={1.5} />
      </div>
    );
  }
  return <img className={className} src={src} alt={name} loading="lazy" />;
}
