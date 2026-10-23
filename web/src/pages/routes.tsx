import type { RouteObject } from "react-router";
import { AppShell } from "@/components/layout/AppShell";
import { DataHealthPage } from "./DataHealthPage";
import { DevStatesPage } from "./DevStatesPage";
import { DocumentDetailPage } from "./DocumentDetailPage";
import { DocumentsPage } from "./DocumentsPage";
import { DocumentVersionPage } from "./DocumentVersionPage";
import { FactProvenancePage } from "./FactProvenancePage";
import { MappingReviewPage } from "./MappingReviewPage";
import { NotFoundPage } from "./NotFoundPage";
import { ReviewPage } from "./ReviewPage";
import { StatusPage } from "./StatusPage";
import { SubjectDetailPage } from "./SubjectDetailPage";
import { SubjectSearchPage } from "./SubjectSearchPage";
import { SubjectsPage } from "./SubjectsPage";
import { SubjectTimelinePage } from "./SubjectTimelinePage";
import { SyntheticDataPage } from "./SyntheticDataPage";
import { TerminologyPage } from "./TerminologyPage";

/** The route table: which page renders at which URL. Pages compose modules and components. */
export const routes: RouteObject[] = [
  {
    path: "/",
    element: <AppShell />,
    children: [
      { index: true, element: <StatusPage /> },
      { path: "review", element: <ReviewPage /> },
      { path: "terminology", element: <TerminologyPage /> },
      { path: "terminology/review", element: <MappingReviewPage /> },
      { path: "facts/:factId/provenance", element: <FactProvenancePage /> },
      { path: "synthetic", element: <SyntheticDataPage /> },
      { path: "data-health", element: <DataHealthPage /> },
      { path: "subjects", element: <SubjectsPage /> },
      { path: "subjects/:subjectId", element: <SubjectDetailPage /> },
      { path: "subjects/:subjectId/timeline", element: <SubjectTimelinePage /> },
      { path: "subjects/:subjectId/search", element: <SubjectSearchPage /> },
      { path: "documents", element: <DocumentsPage /> },
      { path: "documents/:documentId", element: <DocumentDetailPage /> },
      { path: "documents/:documentId/versions/:versionId", element: <DocumentVersionPage /> },
      ...(import.meta.env.DEV ? [{ path: "dev/states", element: <DevStatesPage /> }] : []),
      { path: "*", element: <NotFoundPage /> },
    ],
  },
];
