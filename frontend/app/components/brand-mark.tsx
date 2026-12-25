import Image from "next/image";

export default function BrandMark() {
  return (
    <Image
      className="wordmark-mark"
      src="/brand-logo.png"
      alt=""
      width={31}
      height={31}
    />
  );
}
