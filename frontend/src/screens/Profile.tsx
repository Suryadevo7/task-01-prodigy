import React, { useEffect, useState } from 'react';
import { View, Text, TextInput, Button, StyleSheet, Alert } from 'react-native';
import client from '../api/client';
import { useAuth } from '../state/auth';
import { NativeStackScreenProps } from '@react-navigation/native-stack';
import { RootStackParamList } from '../App';

export default function Profile({ navigation }: NativeStackScreenProps<RootStackParamList, 'Profile'>) {
  const { user, setUser, role, logout } = useAuth();
  const [name, setName] = useState(user?.name || '');
  const [job, setJob] = useState(user?.job || (role === 'babysitter' ? 'Babysitter' : ''));
  const [phone, setPhone] = useState(user?.phone || '');

  const onSave = async () => {
    try {
      const res = await client.put('/profile/me', { name, job, phone });
      setUser(res.data);
      Alert.alert('Saved', 'Profile updated');
    } catch (e: any) {
      Alert.alert('Error', e?.response?.data?.detail || 'Update failed');
    }
  };

  return (
    <View style={styles.container}>
      <Text style={styles.title}>Edit Profile</Text>
      <TextInput placeholder="Name" value={name} onChangeText={setName} style={styles.input} />
      <TextInput placeholder="Job" value={job} onChangeText={setJob} style={styles.input} />
      <TextInput placeholder="Phone" value={phone} onChangeText={setPhone} style={styles.input} />
      <Button title="Save" onPress={onSave} />
      <View style={{ height: 16 }} />
      {role === 'parent' ? (
        <Button title="Go to Dashboard" onPress={() => navigation.navigate('ParentDashboard')} />
      ) : (
        <Button title="Go to Dashboard" onPress={() => navigation.navigate('BabysitterDashboard')} />
      )}
      <View style={{ height: 8 }} />
      <Button title="History" onPress={() => navigation.navigate('History')} />
      <View style={{ height: 8 }} />
      <Button color="#b00" title="Logout" onPress={logout} />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 16 },
  title: { fontSize: 24, fontWeight: 'bold', marginBottom: 16 },
  input: { borderWidth: 1, borderColor: '#ccc', borderRadius: 8, padding: 12, marginVertical: 8 },
});