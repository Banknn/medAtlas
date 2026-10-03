import { useParams } from "react-router";
import { DocumentDetail } from "@/modules/documents/DocumentDetail";

export function DocumentDetailPage() {
  const { documentId = "" } = useParams();
  return <DocumentDetail documentId={documentId} />;
}
