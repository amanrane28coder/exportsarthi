import type {
  Amendment,
  AmendmentResolution,
  Document,
  Obligation,
} from '../../api/client'
import type {
  VachanApi,
  VachanDocumentVersion,
  VachanExtractionResult,
  VachanUploadMetadata,
} from './VachanAmendmentsPanel'

export type VachanModuleApi = VachanApi

const defaultBaseUrl =
  import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, '') ??
  'http://localhost:8000/api/v1'

async function request<T>(
  baseUrl: string,
  path: string,
  init?: RequestInit,
  timeoutMs = 30000,
): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${baseUrl}${path}`, {
      ...init,
      signal: init?.signal ?? AbortSignal.timeout(timeoutMs),
      headers: {
        Accept: 'application/json',
        ...init?.headers,
      },
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'TimeoutError') {
      throw new Error(
        `Request timed out after ${Math.round(timeoutMs / 1000)}s. The document is saved — retry, ` +
          'or check the backend/AI provider.',
      )
    }
    throw error
  }
  if (!response.ok) {
    const body = await response.text()
    let message = body || `Request failed (${response.status})`
    try {
      const parsed = JSON.parse(body) as { detail?: unknown; message?: unknown }
      if (typeof parsed.detail === 'string') message = parsed.detail
      else if (typeof parsed.message === 'string') message = parsed.message
    } catch {
      message = body || `Request failed (${response.status})`
    }
    throw new Error(`${message} (${response.status})`)
  }
  return response.json() as Promise<T>
}

export function createVachanModuleApi(baseUrl = defaultBaseUrl): VachanModuleApi {
  const shipmentPath = (shipmentId: string) =>
    `/shipments/${encodeURIComponent(shipmentId)}/vachan`

  const upload = async (
    shipmentId: string,
    file: File,
    documentType: string,
    metadata: VachanUploadMetadata,
  ): Promise<Document> => {
    const form = new FormData()
    form.set('file', file)
    form.set('document_type', documentType)
    if (metadata.predecessor_document_id) {
      form.set('predecessor_document_id', metadata.predecessor_document_id)
    }
    if (metadata.attachment_of_document_id) {
      form.set('attachment_of_document_id', metadata.attachment_of_document_id)
    }
    const result = await request<{ document: Document }>(
      baseUrl,
      `${shipmentPath(shipmentId)}/documents`,
      { method: 'POST', body: form },
    )
    return result.document
  }

  return {
    uploadDocument: (shipmentId, file, documentType) =>
      upload(shipmentId, file, documentType, {}),
    uploadDocumentVersion: upload,
    extractDocument: (shipmentId, documentId) =>
      request<VachanExtractionResult>(
        baseUrl,
        `${shipmentPath(shipmentId)}/documents/${encodeURIComponent(documentId)}/extract`,
        { method: 'POST' },
        120000,
      ),
    listObligations: (shipmentId) =>
      request<{ items: Obligation[] }>(
        baseUrl,
        `${shipmentPath(shipmentId)}/obligations`,
      ),
    decideObligation: (shipmentId, obligationId, decision, reviewerNote) =>
      request<Obligation>(
        baseUrl,
        `${shipmentPath(shipmentId)}/obligations/${encodeURIComponent(obligationId)}/decision`,
        {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ decision, reviewer_note: reviewerNote }),
        },
      ),
    listAmendments: async (shipmentId) => {
      const history = await request<{
        amendments: Amendment[]
        versions: VachanDocumentVersion[]
      }>(
        baseUrl,
        `${shipmentPath(shipmentId)}/amendments/history`,
      )
      return { items: history.amendments, versions: history.versions }
    },
    resolveAmendment: (shipmentId, amendmentId, decision, reviewerNote) =>
      request<AmendmentResolution>(
        baseUrl,
        `${shipmentPath(shipmentId)}/amendments/${encodeURIComponent(amendmentId)}/resolve`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ decision, reviewer_note: reviewerNote }),
        },
      ),
  }
}
