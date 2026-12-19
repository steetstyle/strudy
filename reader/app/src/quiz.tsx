import { A2uiSurface } from "@kit/a2ui/native";
import { Button, Text } from "@kit/ui-native";
import * as React from "react";
import { View } from "react-native";
import { questions, quizSurface } from "./story";
import { useSurface } from "./ui";

/** Doğrulanmış kaynak ifadelerinden boşluk doldurma. Doğru yanıtı A2UI Decisions grafiği belirler. */
export function Quiz({ items, end }: { items: ReturnType<typeof questions>; end: () => void }) {
  const [step, advance] = React.useState(0);
  const question = items[step];
  const last = step === items.length - 1;
  const processor = useSurface(quizSurface(question, last), (name, context, engine) => {
    if (name === "guess") engine.process({ version: "1.0", updateDataModel: { surfaceId: "quiz", path: "/guess", value: context.index } } as never);
    else if (name === "next" && engine.decisions("quiz")?.get("right")) {
      if (last) end();
      else advance(step + 1);
    }
  }, "en-US", [step, items]);
  return (
    <View className="gap-3">
      <Text role="heading" aria-level={2} variant="h2">{"Find the missing concept · " + (step + 1) + "/" + items.length}</Text>
      <Text className="border-l-4 border-line-brand pl-3 text-reading text-body-lg">{question.prompt}</Text>
      {processor && <A2uiSurface key={step} processor={processor} surfaceId="quiz" />}
      <Button variant="ghost" className="self-start" onPress={end}><Text>Back to studio</Text></Button>
    </View>
  );
}
