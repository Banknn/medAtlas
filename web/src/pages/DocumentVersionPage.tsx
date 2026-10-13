import { useParams } from "react-router";
import { VersionViewer } from "@/modules/documents/VersionViewer";

export function DocumentVersionPage() {
  const { documentId = "", versionId = "" } = useParams();
  return <VersionViewer documentId={documentId} versionId={versionId} />;
}
