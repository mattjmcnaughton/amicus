import type { Preview } from "@storybook/react-vite";
import { MINIMAL_VIEWPORTS } from "storybook/viewport";
import "../src/index.css";
import "../src/ui";

const preview: Preview = {
  parameters: {
    layout: "fullscreen",
    viewport: {
      options: {
        phone: {
          name: "Phone (390 px)",
          styles: { width: "390px", height: "844px" },
          type: "mobile",
        },
        ...MINIMAL_VIEWPORTS,
      },
    },
  },
};
export default preview;
