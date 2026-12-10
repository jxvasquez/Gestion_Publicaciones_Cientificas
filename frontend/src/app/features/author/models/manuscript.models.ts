export type {
  AuthorPayload,
  DraftFileSummary,
  DraftUploadEvent,
  EvaluationFeedback,
  HistoryEntry,
  Manuscript,
  ManuscriptAuthor,
  ManuscriptListParams,
  ManuscriptPayload,
  ManuscriptSnapshot,
  ManuscriptStatus,
  SubmissionResult,
  VersionDownload,
  VersionSummary,
} from '../../../core/models/manuscript.model';

export {
  EDITABLE_STATUSES,
  MANUSCRIPT_STATUSES,
  isEditable,
  nextAction,
  requiresWithdrawalReason,
} from '../../../core/models/manuscript.model';
