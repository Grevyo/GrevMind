import asyncio,io,unittest
from adapters.streaming import Draft,StagedDraft,next_content,next_update,BEGIN,END

class StreamDelivery(unittest.IsolatedAsyncioTestCase):
 async def test_wake_line_is_visible_but_not_saved_as_conversation(self):
  visible=[]
  async def send(text):visible.append(text);return len(visible)-1
  async def edit(handle,text):visible[handle]=text
  draft=StagedDraft(send,edit)
  await draft.accept({'text':'Give me a second to wake up.\n\n','phase':'wake'})
  self.assertEqual(len(visible),1);self.assertEqual(draft.delivered_body,'')
  await draft.accept({'text':'Let me check.\n\n','phase':'acknowledgement'})
  await draft.accept({'text':'The real answer.','phase':'answer'});await draft.flush(final=True)
  self.assertEqual(len(visible),3);self.assertNotIn('wake up',draft.delivered_body)
  self.assertIn('Let me check.',draft.delivered_body);self.assertIn('The real answer.',draft.delivered_body)
 async def test_first_actual_text_is_visible_before_final_answer(self):
  visible=[]
  async def send(text):visible.append(text);return len(visible)-1
  async def edit(handle,text):visible[handle]=text
  draft=Draft(send,edit,clock=lambda:100)
  await draft.accept('A real first sentence. ')
  self.assertEqual(visible,['A real first sentence. '])
  await draft.accept('The rest.\n\n'+BEGIN+'Model: measured'+END)
  await draft.flush(final=True)
  self.assertIn('Model: measured',visible[0]);self.assertNotIn(BEGIN,visible[0])
  self.assertNotIn('Model:',draft.delivered_body)
 async def test_failed_edit_never_records_unseen_generated_text(self):
  visible=[]
  async def send(text):visible.append(text);return 0
  async def edit(*args):raise OSError('fixture send failed')
  draft=Draft(send,edit,clock=lambda:100)
  await draft.accept('First visible sentence. ')
  await draft.accept('Unseen extra sentence.')
  with self.assertRaises(OSError):await draft.flush(final=True)
  self.assertEqual(draft.delivered_body,'First visible sentence. ')
 async def test_long_answer_preserves_order_and_message_limits(self):
  visible=[]
  async def send(text):visible.append(text);return len(visible)-1
  async def edit(handle,text):visible[handle]=text
  draft=Draft(send,edit);await draft.accept('x'*4500);await draft.flush(final=True)
  self.assertTrue(all(len(x)<=1900 for x in visible));self.assertEqual(''.join(visible),'x'*4500)
 def test_a_disconnected_sse_response_is_a_failure(self):
  response=io.BytesIO(b'data: {"choices":[{"delta":{"content":"Partial"}}]}\n\n')
  self.assertEqual(next_content(response),'Partial')
  with self.assertRaisesRegex(RuntimeError,'Incomplete'):next_content(response)
 async def test_research_ack_is_a_separate_message_and_history_is_combined(self):
  visible=[]
  async def send(text):visible.append(text);return len(visible)-1
  async def edit(handle,text):visible[handle]=text
  draft=StagedDraft(send,edit)
  await draft.accept({'text':'Let me check that.\n\n','phase':'acknowledgement'})
  self.assertEqual(len(visible),1)
  await draft.accept({'text':'The sourced answer.','phase':'answer'});await draft.flush(final=True)
  self.assertEqual(len(visible),2);self.assertEqual(visible[0],'Let me check that.\n\n')
  self.assertIn('Let me check that.',draft.delivered_body);self.assertIn('The sourced answer.',draft.delivered_body)
 def test_sse_preserves_phase_without_printing_a_control_marker(self):
  response=io.BytesIO(b'data: {"choices":[{"delta":{"content":"Checking.","grevmind_phase":"acknowledgement"}}]}\n\ndata: [DONE]\n\n')
  self.assertEqual(next_update(response),{'text':'Checking.','phase':'acknowledgement'})

if __name__=='__main__':unittest.main()
