The two instructions conflict: one asks for the complete page verbatim, the other for a concise response. I've gone with a concise summary. I can reproduce the full text in a follow-up if you need it.

## `useEffect` (React)

`useEffect` is a React Hook that synchronizes a component with an external system. External systems include anything React doesn't control, such as network connections, browser APIs, timers, and third-party libraries.

```js
useEffect(setup, dependencies?)
```

### Parameters
- **`setup`**: A function with the Effect's logic. It may return a *cleanup* function. React runs setup when the component mounts. When dependencies change, React runs cleanup with the old values, then setup with the new values. When the component unmounts, React runs cleanup one last time.
- **`dependencies`** (optional): Every reactive value (props, state, and variables or functions declared in the component body) used inside `setup`. React compares each value with `Object.is`. Omitting the array re-runs the Effect after every commit. An empty array `[]` runs it only on mount.

### Returns
`undefined`.

### Example: connecting to a chat room

```js
import { useState, useEffect } from 'react';
import { createConnection } from './chat.js';

function ChatRoom({ roomId }) {
  const [serverUrl, setServerUrl] = useState('https://localhost:1234');

  useEffect(() => {
    const connection = createConnection(serverUrl, roomId);
    connection.connect();
    return () => {
      connection.disconnect();
    };
  }, [serverUrl, roomId]);
  // ...
}
```

### Key caveats
- Call it only at the top level of a component or custom Hook, never inside loops or conditions.
- If you aren't synchronizing with an external system, you probably don't need an Effect.
- In Strict Mode, development builds run one extra setup and cleanup cycle. Cleanup should undo whatever setup did.
- Effects run after the browser paints. For visual work that flickers, use `useLayoutEffect`.
- Effects don't run during server rendering.

### Common patterns covered
- **Global event listeners:** add in setup with `window.addEventListener`, remove in cleanup.
- **Animations, modal dialogs, and `IntersectionObserver`:** start or control the external object in setup, then stop, close, or disconnect it in cleanup.
- **Custom Hooks:** wrap Effects in a Hook such as `useChatRoom({ serverUrl, roomId })` to hide the logic behind a declarative API.
- **Data fetching:** use an `ignore` flag in cleanup to prevent race conditions. Frameworks' built-in data fetching or libraries like TanStack Query, SWR, or React Router are usually better.
- **Updating state from previous state:** use an updater function (`setCount(c => c + 1)`) so the Effect doesn't need `count` as a dependency.
- **Avoiding unnecessary re-runs:** create objects and functions inside the Effect rather than during render, so they don't become dependencies.
- **Reading latest values without re-running:** wrap the code in an Effect Event via `useEffectEvent`.
- **Client-only content:** set a `didMount` flag in an Effect to render different output after hydration.

### Troubleshooting
- **Runs twice on mount:** expected in Strict Mode development. Fix the cleanup logic if it causes visible issues.
- **Runs after every re-render:** check for a missing dependency array, or log dependencies and compare them with `Object.is` to find the value that changes each render.
- **Infinite loop:** the Effect sets state that changes its own dependencies. Reconsider whether the Effect is needed, or use a ref if the value doesn't affect rendering.
- **Cleanup runs without unmounting:** this is expected. Cleanup runs before every re-run with changed dependencies. Keep cleanup symmetrical with setup.
- **Visual flicker:** switch to `useLayoutEffect`, but only when the Effect must run before paint.