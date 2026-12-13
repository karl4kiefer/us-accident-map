#######################################################################################################
# Used to build sub datasets of Accidents (2016-2023) and WeatherEvents (2016-2022)
# Author: Karl Kiefer, Nicholas Price, Aidan Vesto
# Date: Nov 8, 2026
#######################################################################################################
#----------------------------------------------------------------------------------------------------------
import pandas as pd
import numpy as np
#---------------------------------------------------------------------------------------------------------
#read accident and weather csv
address = 'C:\\Users\\nickp\\Documents\\CS366\\'
accident = 'US_Accidents_March23_sampled_500k.csv' #_sampled_500k
weather = 'WeatherEvents_Jan2016-Dec2022.csv'

dfAcc = pd.read_csv(address + accident)
dfWea = pd.read_csv(address + weather)
#--------------------------------------------------------------------------------------------------------
#Accident columns to delete
#End_Time, End_Lat, End_Lng, Country, Turning_loop
dfAcc = dfAcc.drop(columns=['End_Time'])
dfAcc = dfAcc.drop(columns=['End_Lat'])
dfAcc = dfAcc.drop(columns=['End_Lng'])
dfAcc = dfAcc.drop(columns=['Country'])
dfAcc = dfAcc.drop(columns=['Turning_Loop'])

dfAcc = dfAcc.rename(columns={'ID': 'Accident_ID',
                        'Source': 'Source_ID',
                        'Start_Time': 'Time',
                        'Start_Lat': 'Latitude',
                        'Start_Lng': 'Longitude',
                        'Distance(mi)': 'Distance',
                        'Airport_Code': 'Observed_Airport_Code',
                        'Weather_Timestamp': 'Observed_Timestamp',
                        'Temperature(F)': 'Temperature',
                        'Wind_Chill(F)': 'Wind_Chill',
                        'Humidity(%)': 'Humidity',
                        'Pressure(in)': 'Pressure',
                        'Visibility(mi)': 'Visibility',
                        'Wind_Speed(mph)': 'Wind_Speed',
                        'Precipitation(in)': 'Observed_Precipitation',
                        'Weather_Condition': 'Observed_Condition'})

#columns to add
#Source Name and Source URL
dfAcc.insert(3, "Name", np.where(dfAcc["Source_ID"] == "Source1", "MapQuest",
                              np.where(dfAcc["Source_ID"] == "Source2", "Bing", "Other")))
dfAcc.insert(4, "URL", np.where(dfAcc["Source_ID"] == "Source1", "https://www.mapquest.com/",
                             np.where(dfAcc["Source_ID"] == "Source2", "https://www.bingmapsportal.com/", "Unknown")))
# #Weather ID
# observed_ids = [f"O-{i}" for i in range(1, len(dfAcc) + 1)]
# dfAcc.insert(16, "Observed_ID", observed_ids)
# #Infrastructure ID
# infrastructure_ids = [f"I-{i}" for i in range(1, len(dfAcc) + 1)]
# dfAcc.insert(28, "Infrastructure_ID", infrastructure_ids)
# #Period ID
# period_ids = [f"P-{i}" for i in range(1, len(dfAcc) + 1)]
# dfAcc.insert(41, "Period_ID", period_ids)

#Reorder Weather columns to match Observed_Weather table order
OP = dfAcc.pop("Observed_Precipitation")
dfAcc.insert(19, "Observed_Precipitation", OP)
WD = dfAcc.pop("Wind_Direction")
dfAcc.insert(20, "Wind_Direction", WD)
WS = dfAcc.pop("Wind_Speed")
dfAcc.insert(21, "Wind_Speed", WS)
Pr = dfAcc.pop("Pressure")
dfAcc.insert(23, "Pressure", Pr)

#save new csv
dfAcc.to_csv(address + 'US_Accidents_March23_sampled_500k_Cleaned.csv', index = False) #_sampled_500k
#--------------------------------------------------------------------------------------------------------
#Weather columns to delete
dfWea = dfWea.drop(columns=['TimeZone'])
dfWea = dfWea.drop(columns=['LocationLat'])
dfWea = dfWea.drop(columns=['LocationLng'])
dfWea = dfWea.drop(columns=['City'])
dfWea = dfWea.drop(columns=['County'])
dfWea = dfWea.drop(columns=['State'])
dfWea = dfWea.drop(columns=['ZipCode'])

dfWea = dfWea.rename(columns={'EventId': 'Weather_ID',
                        'Severity': 'Weather_Severity',
                        'StartTime(UTC)': 'Start_Time',
                        'EndTime(UTC)': 'End_Time',
                        'Precipitation(in)': 'Precipitation',
                        'AirportCode': 'Airport_Code',})
#save new csv
dfWea.to_csv(address + 'WeatherEvents_Jan2016-Dec2022_Cleaned.csv', index = False)
#--------------------------------------------------------------------------------------------------------
#Swap to cleaned csv's
accident = 'US_Accidents_March23_sampled_500k_Cleaned.csv' #_sampled_500k
weather = 'WeatherEvents_Jan2016-Dec2022_Cleaned.csv'
#--------------------------------------------------------------------------------------------------------
#Create csv files for each entity set and bridge table
#Region
dfAcc = pd.read_csv(address + accident)
dfAcc = dfAcc.drop_duplicates(subset=['County', 'State'])
dfAcc[['County', 'State']].to_csv(address + 'Region.csv', index = False)

#Address
dfAcc = pd.read_csv(address + accident)
dfAcc = dfAcc.drop_duplicates(subset=['Zipcode'])
dfAcc[['Zipcode', 'City', 'Timezone']].to_csv(address + 'Address.csv', index = False)

#Location
dfAcc = pd.read_csv(address + accident)
dfAcc = dfAcc.drop_duplicates(subset=['Latitude', 'Longitude'])
dfAcc[['Latitude', 'Longitude', 'Zipcode']].to_csv(address + 'Location.csv', index = False)

#Observed_Weather
dfAcc = pd.read_csv(address + accident)
dfAcc = dfAcc.drop_duplicates(subset=['Observed_Airport_Code', 'Observed_Timestamp',
    'Temperature', 'Observed_Precipitation', 'Wind_Direction', 'Wind_Speed', 'Wind_Chill', 'Pressure',
    'Humidity', 'Visibility', 'Observed_Condition'])
#Add Observed Weather ID
observed_ids = [f"O-{i}" for i in range(1, len(dfAcc) + 1)]
dfAcc.insert(16, "Observed_ID", observed_ids)
dfAcc[['Observed_ID', 'Observed_Airport_Code', 'Observed_Timestamp',
    'Temperature', 'Observed_Precipitation', 'Wind_Direction',
    'Wind_Speed', 'Wind_Chill', 'Pressure', 'Humidity',
    'Visibility', 'Observed_Condition']].to_csv(address + 'Observed_Weather.csv', index = False)

#Infrastructure
dfAcc = pd.read_csv(address + accident)
dfAcc = dfAcc.drop_duplicates(subset=['Traffic_Calming', 'Traffic_Signal', 'Roundabout',
    'Give_Way', 'Junction', 'Crossing', 'Railway', 'Amenity', 'No_Exit', 'Station', 'Bump', 'Stop'])
#Add Infrastructure ID
infrastructure_ids = [f"I-{i}" for i in range(1, len(dfAcc) + 1)]
dfAcc.insert(27, "Infrastructure_ID", infrastructure_ids)
dfAcc[['Infrastructure_ID', 'Traffic_Calming', 'Traffic_Signal',
    'Roundabout', 'Give_Way', 'Junction', 'Crossing',
    'Railway', 'Amenity', 'No_Exit', 'Station',
    'Bump', 'Stop']].to_csv(address + 'Infrastructure.csv', index = False)

#Fix true/false values not being recognized in mySQL database
dfInf = pd.read_csv(address + 'Infrastructure.csv')

updateCol = dfInf.select_dtypes(include='bool').columns
dfInf[updateCol] = dfInf[updateCol].astype(int)
dfInf.to_csv(address + 'Infrastructure.csv', index=False)

#Period
dfAcc = pd.read_csv(address + accident)
dfAcc = dfAcc.drop_duplicates(subset=['Sunrise_Sunset', 'Civil_Twilight', 'Nautical_Twilight',
    'Astronomical_Twilight'])
#Add Period ID
period_ids = [f"P-{i}" for i in range(1, len(dfAcc) + 1)]
dfAcc.insert(39, "Period_ID", period_ids)
dfAcc[['Period_ID', 'Sunrise_Sunset', 'Civil_Twilight',
    'Nautical_Twilight', 'Astronomical_Twilight']].to_csv(address + 'Period.csv', index = False)

#Belongs
dfAcc = pd.read_csv(address + accident)
dfAcc = dfAcc.drop_duplicates(subset=['State', 'County', 'Zipcode'])
dfAcc[['State', 'County', 'Zipcode']].to_csv(address + 'Belongs.csv', index = False)

#Source
dfAcc = pd.read_csv(address + accident)
dfAcc = dfAcc.drop_duplicates(subset=['Source_ID'])
dfAcc[['Source_ID', 'Name', 'URL']].to_csv(address + 'Source.csv', index = False)

#Weather
dfWea = pd.read_csv(address + weather)
dfWea[['Weather_ID', 'Weather_Severity', 'Type',
     'Precipitation', 'Airport_Code', 'Start_Time',
     'End_Time']].to_csv(address + 'Weather.csv', index = False)
#------------------------------------------------------------------------------------------------
#Add Observed, Infrastructure, and Period ID's to Accident
dfAcc = pd.read_csv(address + accident)
dfInf = pd.read_csv(address + 'Infrastructure.csv')
dfObs = pd.read_csv(address + 'Observed_Weather.csv')
dfPer = pd.read_csv(address + 'Period.csv')

#Add Observed_ID to Accident
ObsMatch = [
    'Observed_Airport_Code', 'Observed_Timestamp', 'Temperature', 'Observed_Precipitation', 'Wind_Direction',
    'Wind_Speed', 'Wind_Chill', 'Pressure', 'Humidity', 'Visibility', 'Observed_Condition'
]
dfMerged = dfAcc.merge(
    dfObs[['Observed_ID'] + ObsMatch],
    on = ObsMatch,
    how = "left"
)
ObsID = dfMerged.pop('Observed_ID')
dfMerged.insert(16, 'Observed_ID', ObsID)

#Add Infrastructure_ID to Accident
InfMatch = [
    'Traffic_Calming', 'Traffic_Signal', 'Roundabout', 'Give_Way', 'Junction', 'Crossing', 'Railway',
    'Amenity', 'No_Exit', 'Station', 'Bump', 'Stop'
]
dfMerged = dfMerged.merge(
    dfInf[['Infrastructure_ID'] + InfMatch],
    on = InfMatch,
    how = "left"
)
InfID = dfMerged.pop('Infrastructure_ID')
dfMerged.insert(28, 'Infrastructure_ID', InfID)

#Add Period_ID to Accident
PerMatch = [
    'Sunrise_Sunset', 'Civil_Twilight', 'Nautical_Twilight', 'Astronomical_Twilight'
]
dfMerged = dfMerged.merge(
    dfPer[['Period_ID'] + PerMatch],
    on = PerMatch,
    how = "left"
)
PerID = dfMerged.pop('Period_ID')
dfMerged.insert(41, 'Period_ID', PerID)

dfMerged.to_csv(address + 'US_Accidents_March23_sampled_500k_Cleaned.csv', index = False)
#-------------------------------------------------------------------------------------------------------------
#Add Weather_ID to Accident
dfAcc = pd.read_csv(address + accident)
dfWea = pd.read_csv(address + weather)

#Convert Time columns to datetime
dfAcc['Time'] = pd.to_datetime(dfAcc['Time'], format='mixed')
dfWea['Start_Time'] = pd.to_datetime(dfWea['Start_Time'], format='mixed')
dfWea['End_Time'] = pd.to_datetime(dfWea['End_Time'], format='mixed')

#Standardize datetime precision
dfAcc['Time'] = dfAcc['Time'].astype('datetime64[ns]')
dfWea['Start_Time'] = dfWea['Start_Time'].astype('datetime64[ns]')
dfWea['End_Time'] = dfWea['End_Time'].astype('datetime64[ns]')

#Sort tables by their respective timestamp columns
dfAcc = dfAcc.sort_values('Time')
dfWea = dfWea.sort_values('Start_Time')

#Match each TimeStamp to the closest preceding StartTime
dfMerged = pd.merge_asof(
    dfAcc[['Accident_ID', 'Severity', 'Time', 'Distance',
    'Description', 'Street', 'Latitude', 'Longitude', 'Zipcode',
    'County', 'State', 'Source_ID', 'Infrastructure_ID',
    'Observed_ID', 'Period_ID']],
    dfWea[['Weather_ID', 'Start_Time', 'End_Time']],
    left_on='Time',
    right_on='Start_Time',
    direction='backward'
)

#Remove Weather_ID where TimeStamp exceeds EndTime
dfMerged.loc[
    dfMerged['Time'] > dfMerged['End_Time'],
    'Weather_ID'
] = pd.NA

#Note: I think this is what lead to Accident rows being skipped in mySQL database
#Fill empty values
#df3['Weather_ID'] = df3['Weather_ID'].fillna('No Match')

#Sort by Accident_ID
dfMerged = dfMerged.sort_values('Accident_ID')

#Accident
dfMerged[['Accident_ID', 'Severity', 'Time', 'Distance',
    'Description', 'Street', 'Latitude', 'Longitude', 'Zipcode',
    'County', 'State', 'Source_ID', 'Infrastructure_ID',
    'Observed_ID', 'Weather_ID', 'Period_ID']].to_csv(address + 'Accident.csv', index = False)