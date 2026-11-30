import { describe, expect, it } from 'vitest'
import { draftAfterSend } from './chatDraft'

describe('draft after send', () => {
  it('keeps the question when the request was refused', () => {
    // 缺少设备凭据时 chat.send 返回 false，用户不该丢掉刚输入的问题。
    expect(draftAfterSend('解释这条记录', '解释这条记录', false)).toBe('解释这条记录')
  })

  it('clears the input when the text was delivered', () => {
    expect(draftAfterSend('解释这条记录', '解释这条记录', true)).toBe('')
  })

  it('keeps newly typed text when the user started the next question', () => {
    expect(draftAfterSend('下一个问题', '解释这条记录', true)).toBe('下一个问题')
  })
})
