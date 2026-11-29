/**
 * Draft text to keep after a send attempt.
 *
 * A refused request (no device credential, external model active) must not wipe
 * what the user typed — they would have to retype the whole question. A
 * delivered request clears the box only if it still holds the sent text, since
 * the user may have started typing the next question while waiting.
 */
export function draftAfterSend(draft: string, sentText: string, delivered: boolean): string {
  if (!delivered) return draft
  return draft.trim() === sentText.trim() ? '' : draft
}
