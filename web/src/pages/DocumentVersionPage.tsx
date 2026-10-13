import { useParams } from "react-router";
import { VersionViewer } from "@/modules/documents/VersionViewer";
import { VersionFacts } from "@/modules/facts/VersionFacts";

export function DocumentVersionPage() {
  const { documentId = "", versionId = "" } = useParams();
  return (
    <VersionViewer
      documentId={documentId}
      versionId={versionId}
      afterParse={({ parsed }) => (
        <VersionFacts documentId={documentId} versionId={versionId} parsed={parsed} />
      )}
    />
  );
}
