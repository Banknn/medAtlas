import { useParams } from "react-router";
import { VersionViewer } from "@/modules/documents/VersionViewer";
import { VersionFacts } from "@/modules/facts/VersionFacts";
import { VersionEmbedding } from "@/modules/search/VersionEmbedding";
import { VersionSearch } from "@/modules/search/VersionSearch";
import { VersionMappings } from "@/modules/terminology/VersionMappings";

export function DocumentVersionPage() {
  const { documentId = "", versionId = "" } = useParams();
  return (
    <VersionViewer
      documentId={documentId}
      versionId={versionId}
      afterParse={({ parsed }) => (
        <>
          <VersionFacts documentId={documentId} versionId={versionId} parsed={parsed} />
          <VersionMappings documentId={documentId} versionId={versionId} />
          <VersionSearch documentId={documentId} versionId={versionId} parsed={parsed} />
          <VersionEmbedding documentId={documentId} versionId={versionId} />
        </>
      )}
    />
  );
}
