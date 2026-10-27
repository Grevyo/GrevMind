import asyncio,io,unittest
from adapters.streaming import Draft,next_content,BEGIN,END

class StreamDelivery(unittest.IsolatedAsyncioTestCase):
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

if __name__=='__main__':unittest.main()
