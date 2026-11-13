"""The static experiment catalogue generator has been retired.

Production reads the current game DT_HAnimCard definitions at runtime through
Scripts/catalogue.lua. Historical catalogue files are regression inputs only;
this script never overwrites the native targets or writes game data.
"""
if __name__ == '__main__':
    print('Experiment discovery is automatic at runtime; no static catalogue generation is required.')
