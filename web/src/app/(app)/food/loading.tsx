import { PageHeaderSkeleton, Bone } from "@/components/ui/skeletons";

export default function Loading() {
  return (
    <div>
      <PageHeaderSkeleton />
      <Bone className="h-[560px] w-full" />
    </div>
  );
}
