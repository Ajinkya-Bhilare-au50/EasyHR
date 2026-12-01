import { PageHeaderSkeleton, Bone } from "@/components/ui/skeletons";

export default function Loading() {
  return (
    <div>
      <PageHeaderSkeleton actions={1} />
      <Bone className="h-[560px] w-full" />
    </div>
  );
}
