// The assistant as a full page — a tab of its own (`/assistant`, services/aiWindow ASSISTANT_PATH): the
// conversations and notes on the left, the conversation beside them. Its header switches back to the drawer or
// the floating window (the layout follows the mode: this tab closes, the drawer opens).
import styled from '@emotion/styled'
import Chat from './index'
import { setMode } from '../../services/aiWindow'

const Frame = styled.div`flex: 1; height: 100%; min-height: 0; display: flex; flex-direction: column; overflow: hidden;`

export default function AssistantPage() {
  return (
    <Frame>
      <Chat mode="page" onMode={setMode} />
    </Frame>
  )
}
