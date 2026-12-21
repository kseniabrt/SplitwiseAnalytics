# SplitwiseAnalytics app requirements
SplitwiseAnalytics application receives Splitwise app collaborative expencses file and displays analytics of the data for personal financial management. 

## App
Use open-source Python Flask to create a web page app interface. Let me know if other tool is more appropriate for app tasks.
App should be able to be ran by running 'python app.py' from SplitwiseAnalytics module. 

## UI
UI should be nice, dark mode, can use bootstrap for instance. It will be refined during versions to be user freindly and convinent.  

## README.md requirements
readme.md should contain:
- How to run the app
- Data structure and short explanation of the Splitwise app output, which is the SplitwiseAnalytics app input, as well as the additional fields this app creates. 

## tests covarage requirements
- Should contain tests folder with a good test coverage for the app, with a tests.md file that explains how to run the tests and tables that shortly explains the tests coverage. 

## General note / context: 
context.md

## Path & Structure:
- Data folder contains export.csv file, an output file from Splitwise app.
- Create a shortened data file with a fixed round amount for each expense item for testing and displaying sample data app. this file should be in git for now.
- Git ignore: add git ignore for data folder content, as well as cache files. tell me if there any more files should be ignored from git.
- requirements.txt file should specify the dependencies and the packages required for the app.
- Output folder should be created and git ignored for app deliverables. 

## App General Features:
An application for visually display, group and analyse collaborative spendings, that makes:

1. User upload data file from Splitwise app, or SplitwiseAnalytics downloaded file (with more fields), or use by default the sample_data from within the app. 

2. Display a table of the data and the categories
- Another field of actual date affiliation should be added and enable the user to modify. 
- Another field of who actually paid the cost per row. 

3. Displays plots of total spendings by month and overall, from and to specific dates
- mainly use of bar plots, but can consider more appropriate visuals.

4. Displays plots of the balances for each participant (overall in dataset)

5. Categorizes items using AI API to groups, and displays categorized dataset for modifications and corrections by user. 
- AI API should make the best guess of categories, even for spelling error items, but highlight the items that are not confidently identified. 
- 3-identifier categories (category, sub-category, and sub-sub category), the latter is a classified repetitive item (e.g. a specific supermarket name).
- User can add a new category and sub-categories for an item. 
- User can modify categories. 
- User modifications should be adjusted and seen in the visual graph displays. 
- Supports english and hebrew items and categories. 
- Initial supported groups: Groceries, Home/Rent, Home/Bills, Home/Other, Car/Maintenance, Car/fuel, Restaurants, Vacations, Home/Streaming, Home/Internet, Home/Music (should be in a config file in the code)

5. User might download the modified dataset for future use in the app or outside it. 


## data context:

input data fields (whithout the app modifications): Date,Description,Category,Cost,Currency,YB,KB

- 'Description' is the item that should be classified by AI, and only the name of the item should be evaluated separately by any AI remote assistance, so that no sensitive data will leak and no aggregated data exposed - important!
- Input 'Category' field is non informative and should be neglected. New classifications should appear in new fields with new informative identifiers. 
- 'YB' and 'KB' are examples of participants in the collaborative expenses share in the Splitwise source app. The values indicates who paid the cost and who owes whom. 

## Data preparation:
Suggest/add preparation steps here. 

## Analysis plots:
Suggest/add plots, and/or add short requirements here. 

