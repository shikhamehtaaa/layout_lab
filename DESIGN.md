## 1. User story

As someone who's planning to move into a new apartment soon, we would like tools that identify furniture and decor that fit our space, budget, and style, so that we can more easily furnish and decorate our new apartments. Our target users are interested in moving into a new place or trying to redesign their current space.

## 2. Design

The flow begins with a POST request at the browser level, sent to app.py. The input guardrail does a sanity check of if the room numbers make sense, if not we return an error message. Afterwards, we create a session with a state that contains the room, currently owned items, requested items, style preferences, and budget constraints. Some of the state properties are sent to a small Gemini model to confirm the request is topical as a guardrail. Then we call the first agent, the designer, that picks products and places them using get_room_brief() to get a brief on the room info. Next, for each item category, the agent calls search_catalog() to find top_k products based on hard filters in size and price and a weighted average of keyword similarity and semantic similarity to the embedded query, and then try_arrangement() programmatically computes coordinates, runs fit checks, and writes oks/errors/warnings to state["last_check"].  The designer agent outputs a plain text plan to state["draft"], and the formatter agent reads state["draft"] and outputs it as a JSON saved as state["plan"], which is parsed into a DesignPlan. The plan is double-checked with enforce_plan() in which the script confirms item ids exist in the catalog, owned furniture is arranged, total cost is in budget-range, and the furniture placements fit the room bounds, which involves outputting an error for blatant room constraint violations while also taking in considerations like flagging overlaps with the door swing box and warning if the spacing between the coffee table and the sofa is unrealistic. If there are errors, the flow runs again up to 6 times, at which point the best layout is selected. Lastly, render.py draws the floor plan from the boxes, and app.py returns the JSON to the browser.

The designer agent reads data about the user from the user request through session state, the IKEA catalog with 3,128 products through search_catalog() from catalog.csv, and Poche data through get_room_brief(), try_arrangement(), check_layout(). The designer agent writes to state["last_check"] and state["draft"]. The formatter agent reads state["draft"]. The formatter agent writes to state["plan"]. The session state is discarded after every request.

The two agents largely interact through reading and writing information to the session state.

![Diagram](IEOR_Final_Diagram.drawio.png)

## 3. Evaluation

Delivering on the user story would require fulfilling the user request, so, in the floor plan, the furniture should remain within budget and match the requested items and style. All of the owned furniture should be accounted for and get placed alongside the suggested purchases in a manner that is physically posisble and logically sound, so leaving walkways and avoiding overlaps.

We created a small eval set of 15 cases looking generally at 10x10 rooms in slightly different configurations, like high ceilings or multiple windows. We explored our features by creating tests with owned furniture, different styles, and variations in budget. We also tested guardrails with off-topic queries.

The current test cases pass if the budget was met, owned items were placed, user notes were adhered to, and non-topical queries were rejected. However, an extension would be for us to design ideal floor plans per query and have a model compare it to the agent output using a rubric, following model-as-a-judge logic against our human-created gold example.

## 4. Token cost

Because we set our google cloud location to global and based on our small evaluation set summary, we found that, on average, we have 201, 951 input tokens and 10, 658 output tokens and Google prices roughly $0.75 per 1 million input tokens and $3.75 per 1 million output tokens. So, we found our cost to be about $0.19 per task.

## 5. Metrics

If we were to scale this project up, we would track task completion rate, specifically looking at if users complete the expected journey of providing room dimensions and furniture preferneces to waiting for a floor plan description and image to render. From a functional standpoint, we would want to track how often the plan, either image or text, failed to render. To understand how to improve our design, we would want to track which fields are most in use to determine what users actually care about when finding a design plan, like if the "style" field often remains blank, it might be worth considering its value. Moreover, if possible, we could add a profile feature to better track repeat users. A repeated user indicates success.

## 6. Risks

Some of the risks we took were exploring spatial reasoning with an LLM, the budget feature, and generating visuals. 

Our project is centered on accurately selecting and placing furniture; however, we were concerned about how much of the workload to place on the LLM. In our eval suite, 11/12 cases testing layout passed, but we noticed that the agent ran through the loop many times so we moved the placement coordinates math into code to improve speed and performance. 

We were hesitant about including budget because we did not have a clear furniture dataset with prices, so we had to generate synthetic price labels. However, we felt that this feature was useful enough that the advantages outweighed the risk. Ultimately, we noticed that a lot of the synthetic prices are on the higher-end, so, in the future, we would want to cross-reference a range of pricing data.

We were unsure about if the floor plan visual would consistently work, but we also felt that it was an integral part of an interior design application. We had to iterate a few times with finding floor plan styles online that we prefered and revising render.py before we ultimately got renderings that effectively distinguish furniture categories while representing placement.

