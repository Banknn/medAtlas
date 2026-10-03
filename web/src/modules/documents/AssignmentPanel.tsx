import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { Button } from "@/components/Button";
import { Field } from "@/components/forms/Field";
import { Message } from "@/components/Message";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { useErrorMessage } from "@/core/api/useErrorMessage";
import styles from "./AssignmentPanel.module.css";
import { type Document, SUBJECT_OPTIONS_LIMIT } from "./api";
import { useCreateAssignment, useSubjectOptions } from "./hooks";

/**
 * Assign a document to a subject, or reassign it with a reason. Assignment is always an explicit
 * action by a person: nothing here suggests or guesses a subject.
 */
export function AssignmentPanel({ document }: { document: Document }) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const subjects = useSubjectOptions();
  const assign = useCreateAssignment(document.id);

  const reassigning = document.subject_state === "assigned";
  const [subjectId, setSubjectId] = useState("");
  const [reason, setReason] = useState("");
  const [subjectError, setSubjectError] = useState<string>();
  const [reasonError, setReasonError] = useState<string>();
  const [saved, setSaved] = useState(false);

  function submit(event: FormEvent) {
    event.preventDefault();
    setSaved(false);
    const missingSubject = subjectId === "";
    const missingReason = reassigning && reason.trim() === "";
    setSubjectError(missingSubject ? t("documents.assignment.subjectRequired") : undefined);
    setReasonError(missingReason ? t("documents.assignment.reasonRequired") : undefined);
    if (missingSubject || missingReason) return;

    assign.mutate(
      {
        action: reassigning ? "reassign" : "assign",
        subjectId,
        reason: reason.trim() || undefined,
      },
      {
        onSuccess: () => {
          setSaved(true);
          setSubjectId("");
          setReason("");
        },
      },
    );
  }

  // A document cannot be reassigned to the subject it already has.
  const choices = subjects.data?.subjects.filter((subject) => subject.id !== document.subject_id);

  return (
    <section aria-labelledby="assignment-heading" className={styles.panel}>
      <h2 id="assignment-heading">{t("documents.assignment.heading")}</h2>
      <p className={styles.explain}>
        {reassigning
          ? t("documents.assignment.assignedExplain")
          : t("documents.assignment.unassignedExplain")}
      </p>

      {subjects.isPending ? (
        <LoadingState label={t("documents.assignment.optionsLoading")} />
      ) : null}
      {subjects.isError ? (
        <ErrorState
          message={t("documents.assignment.optionsError")}
          onRetry={() => void subjects.refetch()}
        />
      ) : null}

      {choices && choices.length === 0 ? (
        <p>
          {t("documents.assignment.noSubjects")}{" "}
          <Link to="/subjects">{t("documents.assignment.createSubject")}</Link>
        </p>
      ) : null}

      {choices && choices.length > 0 ? (
        <form onSubmit={submit} noValidate className={styles.form}>
          <Field label={t("documents.assignment.subject")} error={subjectError}>
            {(control) => (
              <select
                {...control}
                value={subjectId}
                onChange={(event) => setSubjectId(event.target.value)}
              >
                <option value="">{t("documents.assignment.choose")}</option>
                {choices.map((subject) => (
                  <option key={subject.id} value={subject.id}>
                    {subject.display_label}
                  </option>
                ))}
              </select>
            )}
          </Field>
          {subjects.data?.truncated ? (
            <Message tone="info">
              {t("documents.assignment.optionsTruncated", { count: SUBJECT_OPTIONS_LIMIT })}
            </Message>
          ) : null}

          <Field
            label={
              reassigning
                ? t("documents.assignment.reason")
                : t("documents.assignment.reasonOptional")
            }
            error={reasonError}
          >
            {(control) => (
              <input
                {...control}
                value={reason}
                maxLength={1000}
                autoComplete="off"
                onChange={(event) => setReason(event.target.value)}
              />
            )}
          </Field>

          {assign.isError ? <Message tone="error">{errorMessage(assign.error)}</Message> : null}
          {saved ? <Message tone="success">{t("documents.assignment.saved")}</Message> : null}

          <Button type="submit" variant="primary" disabled={assign.isPending}>
            {assign.isPending
              ? t("documents.assignment.saving")
              : reassigning
                ? t("documents.assignment.reassign")
                : t("documents.assignment.assign")}
          </Button>
        </form>
      ) : null}
    </section>
  );
}
